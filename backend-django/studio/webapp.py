"""Same-origin web UI and browser-only checkout. Android uses its existing endpoints."""
import hashlib
import logging
import mimetypes
import uuid
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import authentication, storage, web_payments
from .errors import Problem
from .models import Asset, WebCreditPack, WebPayment
from .web_auth import BrowserAuthentication, BrowserPublic
from . import web_activity

logger = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static" / "motion_web"
FILES = frozenset(("app.js", "app.css", "website-studio.css", "logo.webp", "hero.webp", "long-story.webp", "font-regular.ttf", "font-bold.ttf",
    "card-image.jpg", "card-photo.jpg", "card-text.jpg", "card-story.jpg", "theme.js",
    *[f"brand-v3-{name}{suffix}.webp" for name in ("hero", "image", "photo", "text", "story", "long") for suffix in ("", "-small")],
    *[f"home-v2-{name}{suffix}.webp" for name in ("hero", "image", "photo", "text", "story", "long") for suffix in ("", "-small")]))

FILES = FILES | frozenset(("font-regular.woff2", "font-bold.woff2", "brand-v3-hero.webp", "brand-v3-hero-small.webp"))

FILES = FILES | frozenset(("login-intro.css", "login-intro.js", "studio-intro.mp4", "studio-intro-poster.webp"))

FILES = FILES | frozenset(("home-banner.css", "home-banner.js", "home-banner.mp4", "home-banner-poster.webp"))
FILES = FILES | frozenset(("showcase-video.mp4", "creation-preview.css", "creation-preview.js"))
FILES = FILES | frozenset(("mini-packs.css", "mini-packs.js", "language.css", "language.js", "locales.json", "responsive.css"))

FILES = FILES | frozenset(("square-packs.css",))
FILES = FILES | frozenset(("photo-tools-banner.webp", "photo-tools-hero.webp", "photo-tools-welcome.webp", "photo-example-upscale.webp",
    "photo-example-portrait.webp", "photo-example-background.webp", "photo-example-filter.webp",
    "photo-example-object-remove.webp", "photo-example-background-change.webp"))

@lru_cache(maxsize=64)
def version(name):
    return hashlib.sha256((STATIC/name).read_bytes()).hexdigest()[:16]


def index(request):
    if not settings.WEB_ENABLED:
        raise Http404
    if settings.WEB_PUBLIC_URL and not settings.TESTING:
        from urllib.parse import urlsplit
        if request.get_host() != urlsplit(settings.WEB_PUBLIC_URL).netloc:
            return redirect(settings.WEB_PUBLIC_URL+"/app/")
    web_activity.record(request, "home_view", page="home")
    response = render(request, "web/app.html", {"files": {name.replace(".", "_").replace("-", "_"): f"/app/assets/{version(name)}/{name}" for name in FILES}, "csrf": get_token(request), "welcome": settings.WELCOME_CREDITS})
    response["Cache-Control"] = "no-store, private"
    return web_activity.attach_cookie(response, request)


def asset(request, fingerprint, name):
    if name not in FILES or fingerprint != version(name):
        raise Http404
    etag = '"'+fingerprint+'"'
    if name in ("studio-intro.mp4", "home-banner.mp4", "showcase-video.mp4"):
        from .intro_media import response as intro_response
        return intro_response(request, STATIC/name, etag)
    response = HttpResponseNotModified() if request.headers.get("If-None-Match")==etag else FileResponse((STATIC/name).open("rb"), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")
    response["ETag"] = etag
    response["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


def pricing(request):
    if not settings.WEB_ENABLED:
        raise Http404
    from .experience import web_catalog
    regional, catalog = web_catalog(request)
    offers = []
    for pack in catalog:
        if pack['mini']:
            continue
        amount = pack['amount_paise']
        offers.append(dict(credits=pack['credits'], display_credits=f"{pack['credits']:,}", title=pack['title'],
            amount=web_payments.money(amount) if amount else None, available=pack['available']))
    web_activity.record(request, "pricing_view", page="pricing")
    response = render(request, "web/pricing.html", dict(offers=offers, mini_offers=[p for p in catalog if p["mini"]], pricing_context=regional, currency_symbol="$" if regional["currency"]=="USD" else "\u20b9", test=settings.RAZORPAY_MODE=="test", csrf=get_token(request),
        enabled=settings.RAZORPAY_ENABLED and regional["currency"]=="INR", welcome=settings.WELCOME_CREDITS,
        files={name.replace(".", "_").replace("-", "_"):
        f"/app/assets/{version(name)}/{name}" for name in FILES}))
    return web_activity.attach_cookie(response, request)


def font_asset(request, name):
    if name not in ("font-regular.ttf", "font-bold.ttf"):
        raise Http404
    return redirect(f"/app/assets/{version(name)}/{name}")


class BrowserPrivate(BrowserPublic):
    authentication_classes = [BrowserAuthentication]
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        authentication.rate_limit("web:" + str(request.user.pk), 120)


class Packs(BrowserPrivate):
    def get(self, request):
        from .experience import web_catalog
        regional, packs = web_catalog(request._request)
        enabled = settings.RAZORPAY_ENABLED and regional['currency'] == 'INR'
        return Response({"ok": True, "enabled": enabled, "trial": False, "test": settings.RAZORPAY_MODE=="test",
            "region": regional, "currency": regional['currency'],
            "packs": packs})


class ActivityEvent(BrowserPublic):
    def post(self, request):
        from .request_security import rate_identity
        authentication.rate_limit("web-activity:" + rate_identity(request._request), 120, seconds=60)
        data = request.data if isinstance(request.data, dict) else {}
        action = data.get("action")
        if action not in web_activity.ALLOWED_CLIENT_ACTIONS:
            raise Problem("Unsupported activity event.", 400)
        pack_id = data.get("pack", "")
        if not isinstance(pack_id, str) or len(pack_id) > 64 or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for ch in pack_id):
            raise Problem("Invalid credit pack reference.", 400)
        web_activity.record(request, action, page="mini-packs", pack_id=pack_id)
        response = Response({"ok": True})
        return web_activity.attach_cookie(response, request._request)


class Orders(BrowserPrivate):
    def get(self, request):
        rows = WebPayment.objects.filter(account=request.user).order_by("-created_at", "-id")[:30]
        return Response({"ok": True, "orders": [web_payments.public(row) for row in rows]})

    def post(self, request):
        authentication.rate_limit("web-orders:" + str(request.user.pk), 10)
        pack_id = request.data.get("pack", "") if isinstance(request.data, dict) else ""
        web_activity.record(request, "checkout_attempt", page="credits", pack_id=pack_id if isinstance(pack_id, str) else "", account=request.user)
        from .experience import context
        if context(request._request)['currency'] != 'INR':
            raise Problem("International checkout is awaiting merchant approval. No payment has been created.", 503)
        order = web_payments.create_order(request.user, request.data)
        return Response({"ok": True, "order": web_payments.public(order), "checkout": web_payments.checkout_options(order)}, status=201)


class OrderStatus(BrowserPrivate):
    def post(self, request, identifier):
        row = WebPayment.objects.filter(pk=identifier, account=request.user, provider="razorpay").first()
        if not row:
            raise Problem("Order not found.", 404)
        return Response({"ok": True, "order": web_payments.public(web_payments.reconcile(row))})


from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.parsers import JSONParser


class CheckoutConfirm(BrowserPrivate):
    def post(self, request, identifier):
        authentication.rate_limit("razorpay-confirm:" + str(request.user.pk), 20)
        order = web_payments.verify_checkout(request.user, identifier, request.data)
        return Response({"ok": True, "order": web_payments.public(order)})


class RazorpayWebhook(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    def post(self, request):
        if not settings.RAZORPAY_WEBHOOK_SECRET:
            raise Problem("Razorpay webhook is not configured.", 503)
        if len(request.body) > 256 * 1024:
            raise Problem("Webhook payload is too large.", 413)
        web_payments.process_webhook(request.body, request.headers.get("X-Razorpay-Signature", ""))
        return HttpResponse("OK", content_type="text/plain")


class MediaOpen(BrowserPrivate):
    def get(self, request, identifier):
        asset = Asset.objects.filter(pk=identifier, account=request.user, deleted=False, ready=True).first()
        if not asset:
            raise Problem("Media not found.", 404)
        storage.require_owner_key(asset)
        extension = {"video/mp4": "mp4", "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "audio/wav": "wav"}.get(asset.mime, "media")
        url = storage.client().generate_presigned_url("get_object", Params={"Bucket": settings.S3_BUCKET, "Key": asset.key,
            "ResponseContentDisposition": f'attachment; filename="MotionMagic-{asset.pk}.{extension}"'}, ExpiresIn=60)
        return redirect(url)
