"""Same-origin web UI and browser-only checkout. Android uses its existing endpoints."""
import hashlib
import logging
import mimetypes
import uuid
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.views.decorators.http import require_safe
from rest_framework.parsers import FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import authentication, search_indexing, storage, web_payments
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
STUDIO_FILES = FILES

DISCOVER_FILES = (
    "discover.css", "discover-activity.js", "logo.webp", "brand-v3-hero.webp", "brand-v3-hero-small.webp",
    "home-banner-poster.webp", "home-banner.mp4", "photo-example-upscale.webp",
    "photo-example-portrait.webp", "photo-example-background.webp", "photo-example-filter.webp",
    "photo-example-object-remove.webp", "photo-example-background-change.webp",
)
STORY_PREVIEW_FILES = ("brand-v3-long-small.webp", "brand-v3-photo-small.webp", "home-banner-poster.webp")
FILES = FILES.union(DISCOVER_FILES, STORY_PREVIEW_FILES)

FEATURES = {
    "photo-tools": {
        "label": "Photo Tools",
        "title": "Give your photos a second look.",
        "description": "Restore a favourite portrait, sharpen fine details, or give your subject a whole new backdrop.",
        "action": "Try Photo Tools",
        "studio": "/app/?page=photo-tools",
        "poster": "photo-example-upscale.webp",
        "caption": "Upscale comparison showing a soft image beside a sharper version.",
    },
    "image-to-video": {
        "label": "Image to Video",
        "title": "One photo. A whole new moment.",
        "description": "Add a photo and describe what should move, from a slow camera push to a scene coming to life.",
        "action": "Animate a Photo",
        "studio": "/app/?page=create&mode=photo",
        "poster": "discover-image-to-video-poster.webp",
        "video": "discover-image-to-video.mp4",
        "caption": "Animated demo showing a still castle image beside a camera move.",
    },
    "text-to-video": {
        "label": "Text to Video",
        "title": "Describe it. Watch it move.",
        "description": "Describe a scene, a camera move, and how the light should feel. Start creating from words alone.",
        "action": "Create from Text",
        "studio": "/app/?page=create&mode=text",
        "poster": "discover-text-to-video-poster.webp",
        "video": "discover-text-to-video.mp4",
        "caption": "Animated walkthrough pairing a written prompt with an illustrated scene.",
        "prompt": "A silver-haired traveller beside a neon canal, with cherry blossoms overhead.",
    },
    "long-story": {
        "label": "Long Story",
        "title": "One idea. A whole story.",
        "description": "Build a one-to-five-minute video from a single idea. Add reference photos or a clip to guide the scene and characters.",
        "action": "Create a Long Story",
        "studio": "/app/?page=create&mode=long",
        "poster": "discover-long-story-poster.webp",
        "video": "discover-long-story.mp4",
        "caption": "Animated walkthrough from storyboard to scene creation to final video.",
    },
}
FEATURE_LINKS = tuple(
    (feature, search_indexing.FEATURE_PATHS[feature], details["label"])
    for feature, details in FEATURES.items()
)
FEATURE_MEDIA = frozenset(
    details[asset] for details in FEATURES.values() for asset in ("poster", "video") if asset in details
)
FILES = FILES.union(FEATURE_MEDIA)

@lru_cache(maxsize=len(FILES))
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
    video_studio_enabled = False
    plan_mode = ""
    if settings.VIDEO_STUDIO_ENABLED and settings.VIDEO_STUDIO_WEB_PREVIEW_ENABLED:
        from .video_studio_access import preview_allowed
        from .video_studio_plans import assigned_plan, plan_name
        account = web_activity._account_from_session(request)
        video_studio_enabled = preview_allowed(account, browser=True)
        if video_studio_enabled:
            plan_mode = assigned_plan(account)
    response = render(request, "web/app.html", {"files": {name.replace(".", "_").replace("-", "_"): f"/app/assets/{version(name)}/{name}" for name in STUDIO_FILES}, "csrf": get_token(request), "welcome": settings.WELCOME_CREDITS,
        "video_studio_enabled": video_studio_enabled, "plan_mode": plan_mode,
        "plan_name": plan_name(plan_mode) if plan_mode else ""})
    response["Cache-Control"] = "no-store, private"
    return web_activity.attach_cookie(response, request)


@require_safe
def discover(request):
    return _render_landing(request, "/discover/", "web/discover.html", DISCOVER_FILES, "discover")


@require_safe
def feature_landing(request, feature):
    details = FEATURES[feature]
    assets = {details["poster"]}
    if details.get("video"):
        assets.add(details["video"])
    if feature == "long-story":
        assets.update(STORY_PREVIEW_FILES)
    if feature == "image-to-video":
        assets.add("brand-v3-photo-small.webp")
    return _render_landing(
        request, search_indexing.FEATURE_PATHS[feature], "web/feature_landing.html",
        assets.union(DISCOVER_FILES), feature, feature=feature, details=details,
        poster=_asset_url(details["poster"]),
        video=_asset_url(details["video"]) if details.get("video") else "",
    )


def _asset_url(name):
    return f"/app/assets/{version(name)}/{name}"


def _render_landing(request, path, template, assets, landing_page, **context):
    if not settings.WEB_ENABLED:
        raise Http404
    canonical = search_indexing.public_origin() + path
    if settings.WEB_PUBLIC_URL and not settings.TESTING and request.get_host().lower() != urlsplit(canonical).netloc.lower():
        return redirect(canonical)
    files = {
        name.replace(".", "_").replace("-", "_"): _asset_url(name)
        for name in assets
    }
    response = render(request, template, {
        "files": files, "canonical": canonical, "feature_links": FEATURE_LINKS,
        "landing_page": landing_page, "csrf": get_token(request),
        **context,
    })
    prefetch = "prefetch" in (request.headers.get("Sec-Purpose") or request.headers.get("Purpose", "")).lower()
    if request.method == "GET" and not prefetch:
        web_activity.record(request, "landing_view", page=landing_page)
    return web_activity.attach_cookie(response, request)


def asset(request, fingerprint, name):
    if name not in FILES or fingerprint != version(name):
        raise Http404
    etag = '"'+fingerprint+'"'
    if name.endswith(".mp4"):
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
        f"/app/assets/{version(name)}/{name}" for name in STUDIO_FILES}))
    return web_activity.attach_cookie(response, request)


def font_asset(request, name):
    if name not in ("font-regular.ttf", "font-bold.ttf", "font-regular.woff2", "font-bold.woff2"):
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


class LandingActivityEvent(BrowserPublic):
    parser_classes = [FormParser, JSONParser]

    def post(self, request):
        from .request_security import rate_identity
        authentication.rate_limit("landing-activity:" + rate_identity(request._request), 120, seconds=60)
        data = request.data
        if not isinstance(data, dict):
            raise Problem("Invalid landing activity.", 400)
        page, action, target = (data.get(key, "") for key in ("page", "action", "target"))
        if not all(isinstance(value, str) for value in (page, action, target)):
            raise Problem("Invalid landing activity.", 400)
        if page not in web_activity.LANDING_PAGES or action not in web_activity.LANDING_CLICK_ACTIONS:
            raise Problem("Unsupported landing activity.", 400)
        if target not in ("", "terms", "privacy", "demo", *web_activity.LANDING_PAGES):
            raise Problem("Unsupported navigation target.", 400)
        web_activity.record(request, action, page=page, target=target)
        return web_activity.attach_cookie(Response(status=204), request._request)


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
