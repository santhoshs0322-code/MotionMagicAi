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

logger = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static" / "motion_web"
FILES = frozenset(("app.js", "app.css", "logo.webp", "hero.webp", "long-story.webp", "font-regular.ttf", "font-bold.ttf",
    "card-image.jpg", "card-photo.jpg", "card-text.jpg", "card-story.jpg", "theme.js"))

FILES = FILES | frozenset(("font-regular.woff2", "font-bold.woff2", "brand-v3-hero.webp", "brand-v3-hero-small.webp"))

FILES = FILES | frozenset(("login-intro.css", "login-intro.js", "studio-intro.mp4", "studio-intro-poster.webp"))
FILES = FILES | frozenset(("home-banner.css", "home-banner.js", "home-banner.mp4", "home-banner-poster.webp"))
FILES = FILES | frozenset(("showcase-video.mp4", "creation-preview.css", "creation-preview.js"))

FILES = FILES | frozenset(("mini-packs.css", "mini-packs.js", "language.css", "language.js", "locales.json"))

FILES = FILES | frozenset(("responsive.css",))

FILES = FILES | frozenset(("square-packs.css",))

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
    response = render(request, "web/app.html", {"files": {name.replace(".", "_").replace("-", "_"): f"/app/assets/{version(name)}/{name}" for name in FILES}, "csrf": get_token(request), "welcome": settings.WELCOME_CREDITS})
    response["Cache-Control"] = "no-store, private"
    return response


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
    return render(request, "web/pricing.html", dict(offers=offers, mini_offers=[p for p in catalog if p["mini"]], pricing_context=regional, currency_symbol="$" if regional["currency"]=="USD" else "\u20b9", test=settings.PAYU_MODE=="test", csrf=get_token(request),
        enabled=settings.PAYU_ENABLED and regional["currency"]=="INR", welcome=settings.WELCOME_CREDITS,
        files={name.replace(".", "_").replace("-", "_"):
        f"/app/assets/{version(name)}/{name}" for name in FILES}))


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
        enabled = settings.PAYU_ENABLED and regional['currency'] == 'INR'
        sandbox = WebCreditPack.objects.filter(pk="web-sandbox-test", enabled=True).first() if enabled and settings.PAYU_MODE=="test" else None
        return Response({"ok": True, "enabled": enabled, "trial": False, "test": settings.PAYU_MODE=="test",
            "region": regional, "currency": regional['currency'],
            "sandbox_pack": dict(id=sandbox.pk, title=sandbox.title, credits=sandbox.credits,
                amount_paise=sandbox.amount_paise, currency="INR") if sandbox else None, "packs": packs})


class Orders(BrowserPrivate):
    def get(self, request):
        rows = WebPayment.objects.filter(account=request.user).order_by("-created_at", "-id")[:30]
        return Response({"ok": True, "orders": [web_payments.public(row) for row in rows]})

    def post(self, request):
        authentication.rate_limit("web-orders:" + str(request.user.pk), 10)
        from .experience import context
        if context(request._request)['currency'] != 'INR':
            raise Problem("International checkout is awaiting merchant approval. No payment has been created.", 503)
        return Response({"ok": True, "order": web_payments.public(web_payments.create_order(request.user, request.data))}, status=201)


class OrderStatus(BrowserPrivate):
    def post(self, request, identifier):
        row = WebPayment.objects.filter(pk=identifier, account=request.user).first()
        if not row:
            raise Problem("Order not found.", 404)
        return Response({"ok": True, "order": web_payments.public(web_payments.reconcile(row))})


class Checkout(BrowserPrivate):
    def get(self, request, identifier):
        row = WebPayment.objects.filter(pk=identifier, account=request.user).first()
        if not row:
            raise Problem("Order not found.", 404)
        return render(request._request, "web/checkout.html", dict(fields=web_payments.checkout_fields(row),
            order=row, amount=web_payments.money(row.amount_paise), test=row.mode=="test",
            theme_js=f"/app/assets/{version('theme.js')}/theme.js",
            target="https://secure.payu.in/_payment" if row.mode=="live" else "https://test.payu.in/_payment"))


from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.parsers import FormParser, JSONParser


class GatewayReturn(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [FormParser, JSONParser]

    def post(self, request):
        web_payments.require_config()
        fields = request.data.dict() if hasattr(request.data, "dict") else request.data
        if not isinstance(fields, dict) or any(not isinstance(v, str) for v in fields.values()) or not web_payments.valid_callback(fields):
            raise Problem("PayU response could not be verified.", 400)
        try:
            identifier = uuid.UUID(fields.get("txnid", ""))
        except ValueError:
            raise Problem("Invalid payment reference.", 400) from None
        row = WebPayment.objects.filter(pk=identifier).first()
        if not row:
            raise Problem("Order not found.", 404)
        authentication.rate_limit("payu-callback:"+str(row.pk), 30)
        webhook = request.path.endswith("/webhook/")
        try:
            row = web_payments.reconcile(row)
        except Problem as exc:
            # A browser return is navigation; the payment worker can finish
            # verification later. Webhooks must retain retryable failures.
            if webhook or exc.status_code != 503:
                raise
        if webhook:
            if row.state=="pending":
                raise Problem("Payment verification is pending. PayU may retry this notification.", 503)
            return HttpResponse("OK", content_type="text/plain")
        response = redirect("/app/?payment="+str(row.pk))
        response.status_code = 303
        return response


class RefundNotice(GatewayReturn):
    def post(self, request):
        # Refund callbacks are hints, not proof. Fetch all refunds from PayU.
        web_payments.require_config()
        data = request.data
        if data.get("key") != settings.PAYU_KEY:
            raise Problem("Invalid refund notification.", 400)
        try:
            identifier = uuid.UUID(data.get("merchantTxnId", ""))
        except (ValueError, TypeError, AttributeError):
            raise Problem("Invalid payment reference.", 400) from None
        row = WebPayment.objects.filter(pk=identifier).first()
        if not row:
            raise Problem("Order not found.", 404)
        authentication.rate_limit("payu-refund:"+str(row.pk), 30)
        # Use a short lease to coalesce retries, without waiting 12 hours for a refund.
        from django.utils import timezone
        from datetime import timedelta
        WebPayment.objects.filter(pk=row.pk, check_after__gt=timezone.now()+timedelta(minutes=1)).update(check_after=timezone.now())
        web_payments.reconcile(row)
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
