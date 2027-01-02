import uuid
import ipaddress
import logging
import base64
import json
from datetime import datetime, timezone as dt_timezone
from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.pagination import CursorPagination
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from . import authentication, services, storage, billing, account_lifecycle
from .models import Account, Wallet, Ledger, Revocation, RefreshSession, Job, Asset, Product, Purchase, Subscription, UserFeedback, ContentReport, CreationShare
from .models import DailyInspirationInstallation, DailyInspirationSchedule
from .errors import Problem
from .job_pagination import job_page
from .web_auth import BrowserAuthentication

logger = logging.getLogger(__name__)

def ok(**data):
    return Response({"ok": True, **data})

def body(request, allowed):
    value = request.data
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise Problem("Request contains unsupported fields.")
    return value

class Page(CursorPagination):
    page_size = 30
    ordering = "-created_at"

def page(request, queryset, serialize):
    paginator = Page()
    rows = paginator.paginate_queryset(queryset, request)
    return ok(results=[serialize(row) for row in rows], next=paginator.get_next_link())

class Public(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

class Private(APIView):
    authentication_classes = [authentication.MotionAuthentication, BrowserAuthentication]
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        authentication.rate_limit("account:" + str(request.user.pk), 120)

class Health(Public):
    def get(self, request):
        return ok(service="motionmagic-django")

class Ready(Public):
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        cache.set("motion:readiness", True, 10)
        if cache.get("motion:readiness") is not True:
            raise Problem("Cache unavailable.", 503)
        return ok()

class AuthConfig(Public):
    def get(self, request):
        return ok(appId="motionmagic", enabled=settings.AUTH_ENABLED, googleWebClientId=settings.GOOGLE_CLIENT_ID if settings.AUTH_ENABLED else "")

class SignIn(Public):
    def post(self, request):
        if not settings.AUTH_ENABLED:
            raise Problem("Sign-in is not enabled.", 503)
        from .request_security import rate_identity
        peer = rate_identity(request)
        authentication.rate_limit("login:" + peer, 30)
        data = body(request, ("app", "idToken"))
        token = data.get("idToken")
        if data.get("app") != "motionmagic" or not isinstance(token, str) or not 20 <= len(token) <= 10000:
            raise Problem("A MotionMagic Google identity token is required.")
        try:
            profile = authentication.verify_google(token)
        except Exception as exc:
            # Never log an ID token or its claims. The exception type is enough to diagnose
            # certificate, network and audience failures from Render's server logs.
            logger.warning("google_identity_verification_failed error_type=%s", type(exc).__name__)
            raise Problem("Google identity could not be verified.", 401) from None
        try:
            with transaction.atomic():
                account, created = Account.objects.get_or_create(google_sub=profile["sub"], defaults={"email": profile["email"], "name": str(profile.get("name", profile["email"]))[:200]})
                account = Account.objects.select_for_update().get(pk=account.pk)
                blocked = account_lifecycle.blocked_response(account, "android")
                if blocked is not None:
                    return blocked
                account.email = profile["email"]
                account.name = str(profile.get("name", profile["email"]))[:200]
                picture = profile.get("picture", "")
                account.picture = picture[:2048] if isinstance(picture, str) and picture.startswith("https://") else ""
                account.save(update_fields=["email", "name", "picture"])
                Wallet.objects.get_or_create(account=account)
                services.grant_welcome_credits(account)
                refresh_token = authentication.issue_refresh(account)
        except Problem:
            raise
        except Exception:
            # This is intentionally after token verification and excludes the token/profile.
            # Render receives the database traceback needed to identify missing migrations.
            logger.exception("google_sign_in_account_provisioning_failed")
            raise
        return ok(token=authentication.issue_token(account), refreshToken=refresh_token, user=authentication.account_public(account))

class Refresh(Public):
    def post(self, request):
        data = body(request, ("refreshToken",))
        presented = data.get("refreshToken")
        if not isinstance(presented, str) or not 40 <= len(presented) <= 256:
            raise Problem("Invalid saved session.", 401)
        authentication.rate_limit("refresh:" + authentication.digest(presented), 5)
        account, refresh_token = authentication.rotate_refresh(presented)
        return ok(token=authentication.issue_token(account), refreshToken=refresh_token, user=authentication.account_public(account))


class RestoreAccount(Public):
    def post(self, request):
        if not settings.AUTH_ENABLED:
            raise Problem("Sign-in is not enabled.", 503)
        data = body(request, ("restoreToken", "confirm"))
        if data.get("confirm") is not True:
            raise Problem("Confirm that you want to restore your account.")
        token = data.get("restoreToken")
        if not isinstance(token, str):
            raise Problem("Sign in with Google again.", 401)
        with transaction.atomic():
            account = account_lifecycle.restore(token, "android")
            refresh_token = authentication.issue_refresh(account)
        return ok(token=authentication.issue_token(account), refreshToken=refresh_token, user=authentication.account_public(account))


class DeleteAccount(Private):
    def post(self, request):
        if body(request, ("confirm",)).get("confirm") != "DELETE":
            raise Problem("Confirm account deletion by sending DELETE.")
        channel = "web" if isinstance(request.auth, dict) and "web_session" in request.auth else "android"
        saved = account_lifecycle.request_deletion(request.user, channel)
        response = ok(deleted_at=saved.deleted_at.isoformat(), recovery_deadline=account_lifecycle.deadline(saved).isoformat())
        response.delete_cookie(settings.WEB_SESSION_COOKIE, path="/", samesite="Lax")
        return response

class RevokeRefresh(Public):
    def post(self, request):
        data = body(request, ("refreshToken",))
        token = data.get("refreshToken")
        if isinstance(token, str) and 40 <= len(token) <= 256:
            RefreshSession.objects.filter(token_hash=authentication.digest(token)).update(revoked_at=timezone.now())
        return ok()

class Me(Private):
    def get(self, request):
        return ok(appId="motionmagic", user=authentication.account_public(request.user))

class Logout(Private):
    authentication_classes = [authentication.MotionAuthentication]
    def post(self, request):
        claims = request.auth
        Revocation.objects.get_or_create(jti_hash=authentication.digest(claims["jti"]), defaults={"expires_at": datetime.fromtimestamp(claims["exp"], dt_timezone.utc)})
        cache.set("motion:revoked:" + authentication.digest(claims["jti"]), True, max(1, claims["exp"] - int(timezone.now().timestamp())))
        data = body(request, ("refreshToken",))
        refresh_token = data.get("refreshToken")
        if isinstance(refresh_token, str) and 40 <= len(refresh_token) <= 256:
            RefreshSession.objects.filter(token_hash=authentication.digest(refresh_token), account=request.user).update(revoked_at=timezone.now())
        return ok()

class Capabilities(Public):
    def get(self, request):
        rates = list(services.enabled_rates().order_by("slug")[:200])
        return ok(local=["photo_animation", "device_voice", "local_projects"], cloud=[{
            "id": r.pk, "title": r.title, "kind": r.kind, "model": r.provider_model, "max_units": r.max_units, "config": r.config,
            "required_plan": services.minimum_plan(r),
            "minimum_units": min(r.config.get("durations", [5])) if r.kind == "video" else 1,
            "minimum_charge_paise": services.price(r.unit_cost_paise * (min(r.config.get("durations", [5])) if r.kind == "video" else 1) + r.overhead_paise + r.config.get("plan_cost", 0)),
            "credit_prices": {str(units): services.price(r.unit_cost_paise * units + r.overhead_paise + r.config.get("plan_cost", 0))
                              for units in (r.config.get("durations", [5]) if r.kind == "video" else [1])},
        } for r in rates], deferred_input_quotes=True, billing=settings.PLAY_ENABLED and bool(rates), subscriptions=settings.PLAY_ENABLED and settings.SUBSCRIPTIONS_ENABLED, currency="CREDITS", credit_value_usd_cents=0.5, markup_bps=settings.MARKUP_BPS)

class DailyInspirationOfferConfig(Private):
    def get(self, request):
        return ok(offer_enabled=DailyInspirationSchedule.objects.filter(pk=1, offer_enabled=True).exists())


class DailyInspirationRegistration(Private):
    def post(self, request):
        data = body(request, ("installation_id", "enabled", "revision"))
        raw_id, enabled, revision = data.get("installation_id"), data.get("enabled"), data.get("revision")
        if not isinstance(raw_id, str) or len(raw_id) != 36 or type(enabled) is not bool or type(revision) is not int or not 0 < revision < 2**63:
            raise Problem("Invalid notification registration.")
        try:
            identifier = uuid.UUID(raw_id)
        except ValueError:
            raise Problem("Invalid notification installation.") from None
        if identifier.version != 4:
            raise Problem("Invalid notification installation.")
        authentication.rate_limit("daily-inspiration-registration:" + str(request.user.pk), 30, seconds=60)
        # The app keeps this random identifier private. Its latest report owns the
        # installation so signing in as another user cannot count the phone twice.
        with transaction.atomic():
            installation, created = DailyInspirationInstallation.objects.select_for_update().get_or_create(
                pk=identifier, defaults={"account": request.user, "enabled": enabled, "revision": revision},
            )
            if not created and revision > installation.revision:
                installation.account = request.user
                installation.enabled = enabled
                installation.revision = revision
                installation.save(update_fields=["account", "enabled", "revision", "last_reported_at"])
        return ok()


class WalletView(Private):
    def get(self, request):
        with transaction.atomic():
            services.grant_welcome_credits(request.user)
            wallet = services.wallet_for_update(request.user)
        return ok(currency="CREDITS", balance_paise=wallet.balance_paise, held_paise=wallet.held_paise, available_paise=wallet.available_paise,
                  balance_credits=wallet.balance_paise, held_credits=wallet.held_paise, available_credits=wallet.available_paise, web_testing=None,
                  monthly_credits=max(0, wallet.monthly_available_paise), monthly_expires_at=wallet.monthly_expires_at,
                  topup_credits=max(0, wallet.topup_available_paise), free_credits=max(0, wallet.free_available_paise),
                  billing_account_id=authentication.digest(str(request.user.pk)))

class Transactions(Private):
    def get(self, request):
        return page(request, Ledger.objects.filter(account=request.user), lambda row: {"id": str(row.pk), "kind": row.kind, "balance_delta_paise": row.balance_delta, "held_delta_paise": row.held_delta, "balance_after_paise": row.balance_after, "held_after_paise": row.held_after, "created_at": row.created_at, "reference": row.reference})

class Quotes(Private):
    def post(self, request):
        authentication.rate_limit("quotes:" + str(request.user.pk), 20)
        quote = services.create_quote(request.user, request.data)
        with transaction.atomic():
            services.grant_welcome_credits(request.user)
            wallet = services.wallet_for_update(request.user)
        return ok(id=str(quote.pk), currency="CREDITS", maximum_charge_paise=quote.charge_paise, maximum_credits=quote.charge_paise,
                  available_credits=wallet.available_paise, expires_at=quote.expires_at, markup_bps=quote.markup_bps, title=quote.rate.title)

def job_public(job, thumbnail_s3=None):
    payload = job.quote.payload
    thumbnail = None
    if thumbnail_s3 is not None and job.output_id and job.output.account_id == job.account_id and not job.output.deleted:
        try:
            thumbnail = storage.thumbnail_url(job.output, thumbnail_s3)
        except Exception:
            pass  # Preview availability must not make history unavailable.
    public = {"id": str(job.pk), "state": job.state, "maximum_charge_paise": job.quote.charge_paise, "charged_paise": job.charged_paise, "output_asset_id": str(job.output_id) if job.output_id else None, "error_code": job.error_code, "created_at": job.created_at, "poll_after_seconds": 30 if job.state not in services.TERMINAL else None,
            "thumbnail_url": thumbnail, "thumbnail_state": job.output.thumbnail_state if job.output_id and job.output.account_id == job.account_id and not job.output.deleted else "none",
            "story_scenes_done": job.provider_context.get("scenes_done", 0),
            "story_scenes_total": payload.get("units", 0) // 15 if payload.get("model") == "motion:long-story" else 0,
            "title": payload.get("prompt", "AI creation")[:55], "kind": payload.get("kind"), "aspect_ratio": payload.get("aspect_ratio"), "duration": payload.get("units", 0) if payload.get("kind") == "video" else 0}
    if thumbnail and job.output.mime == "video/mp4":
        public["thumbnail_size"] = job.output.thumbnail_size
    if payload.get("video_studio_export"):
        public["duration"] = payload.get("duration", payload["units"])
        if job.provider_context.get("voice_cuts"):
            public["duration"] = round(job.provider_context["voice_cuts"][-1] / 24)
        public["studio_progress"] = job.provider_context.get("studio_stage", "queued")
        if payload.get("scene_voiceover"):
            public["story_scenes_total"] = len(payload["scenes"])
    elif payload.get("video_studio_generation") or payload.get("video_studio_trial"):
        public["studio_progress"] = "motion"
    return public


def job_rows_public(rows):
    s3 = None
    if any(row.output_id and row.output.account_id == row.account_id and not row.output.deleted and row.output.thumbnail_state == "ready" for row in rows):
        try:
            s3 = storage.client()  # One signer per page; no S3 HEAD/GET or provider polling here.
        except Exception:
            logger.warning("project_thumbnail_signing_unavailable")
    return [job_public(row, s3) for row in rows]

class Jobs(Private):
    def get(self, request):
        scope = request.query_params.get("scope", "recent")
        if scope not in ("recent", "active"):
            raise Problem("Unknown job list scope.")
        jobs = Job.objects.filter(account=request.user).select_related("quote", "output")
        if scope == "active":
            jobs = jobs.filter(state__in=services.ACTIVE_STATES)
        tracked = request.query_params.get("tracked", "")
        identifiers = set()
        if tracked:
            raw_ids = tracked.split(",")
            if len(raw_ids) > 12:
                raise Problem("Track at most 12 generation jobs.")
            try:
                identifiers = {uuid.UUID(value) for value in raw_ids}
            except ValueError:
                raise Problem("Invalid tracked generation job.") from None
        current, next_cursor, next_url = job_page(request, jobs, scope)
        if identifiers:
            # Tracked recovery records must not change the history page boundary.
            # Both queries are account-scoped; browsing never contacts a provider.
            saved = Job.objects.filter(account=request.user, pk__in=identifiers).select_related("quote", "output")
            combined = {row.pk: row for row in current}
            combined.update({row.pk: row for row in saved})
            current = sorted(combined.values(), key=lambda row: (row.created_at, row.pk), reverse=True)
        return ok(results=job_rows_public(current), next=next_url, next_cursor=next_cursor,
                  has_more=bool(next_cursor), tracked_supported=True)
    def post(self, request):
        data = body(request, ("quote_id", "asset_id", "reference_image_ids"))
        with transaction.atomic():
            browser = isinstance(request.auth, dict) and bool(request.auth.get("web_session"))
            job, created = services.submit_job(request.user, data.get("quote_id"), request.headers.get("Idempotency-Key"), data.get("asset_id"), data.get("reference_image_ids"))
            if browser:
                from .models import WebGeneration
                WebGeneration.objects.get_or_create(job=job, defaults={"testing": False})
        return Response({"ok": True, **job_public(job)}, status=202 if created else 200)

class JobDetail(Private):
    def get(self, request, identifier):
        try:
            job = Job.objects.select_related("quote", "output").get(pk=identifier, account=request.user)
        except Job.DoesNotExist:
            raise Problem("Job not found.", 404) from None
        return ok(**job_rows_public([job])[0])
    def delete(self, request, identifier):
        return ok(**job_public(services.cancel_job(request.user, identifier)))

def asset_public(asset):
    return {"id": str(asset.pk), "mime": asset.mime, "size": asset.size, "ready": asset.ready, "created_at": asset.created_at, "thumbnail_state": asset.thumbnail_state}

class Assets(Private):
    def get(self, request):
        return page(request, Asset.objects.filter(account=request.user, deleted=False, ready=True), asset_public)
    def post(self, request):
        authentication.rate_limit("uploads:" + str(request.user.pk), 20)
        data = body(request, ("mime", "size", "kind"))
        asset, upload = storage.begin_upload(request.user, data.get("mime"), data.get("size"), data.get("kind", "image"))
        return ok(asset=asset_public(asset), upload=upload, expires_in=300)

class AssetDetail(Private):
    def find(self, request, identifier):
        try:
            asset = Asset.objects.get(pk=identifier, account=request.user, deleted=False)
        except Asset.DoesNotExist:
            raise Problem("Media not found.", 404) from None
        storage.require_owner_key(asset)
        return asset
    def post(self, request, identifier):
        return ok(asset=asset_public(storage.confirm_upload(self.find(request, identifier))))
    def get(self, request, identifier):
        asset = self.find(request, identifier)
        if not asset.ready:
            raise Problem("Media upload is incomplete.", 409)
        return ok(url=storage.download(asset), expires_in=60, asset=asset_public(asset))
    def delete(self, request, identifier):
        asset = self.find(request, identifier)
        used = Q(quote__payload__asset_id=str(identifier))
        for index in range(4):
            used |= Q(**{f"quote__payload__reference_images__{index}__id": str(identifier)})
        if Job.objects.filter(used, account=request.user, state__in=services.ACTIVE_STATES).exists():
            raise Problem("Media is used by an active job.", 409)
        # Delete S3 first; retry is safe, and a failed delete never reports success.
        if asset.thumbnail_key:
            if asset.thumbnail_key != asset.key + ".thumbnail.jpg":
                raise Problem("Preview ownership is invalid.", 503)
            storage.client().delete_object(Bucket=settings.S3_BUCKET, Key=asset.thumbnail_key)
        storage.client().delete_object(Bucket=settings.S3_BUCKET, Key=asset.key)
        asset.deleted = True
        asset.save(update_fields=["deleted"])
        return ok()


class AssetThumbnail(Private):
    def get(self, request, identifier):
        try:
            asset = Asset.objects.get(pk=identifier, account=request.user, deleted=False, ready=True)
        except Asset.DoesNotExist:
            raise Problem("Media not found.", 404) from None
        return ok(url=storage.thumbnail_url(asset), expires_in=300, size=asset.thumbnail_size, mime="image/jpeg")

class Products(Private):
    def get(self, request):
        products = Product.objects.filter(enabled=True, credit_paise__gt=0).exclude(pk__in=billing.RETIRED_CREDIT_SKUS).order_by("credit_paise")[:30] if settings.PLAY_ENABLED else []
        return ok(currency="CREDITS", products=[{"sku": p.pk, "title": p.title, "credit_paise": p.credit_paise, "credits": p.credit_paise} for p in products])

class ActivityEvent(Private):
    """Record authenticated Android funnel events; identity always comes from auth."""
    def post(self, request):
        from . import web_activity
        authentication.rate_limit("android-activity:" + str(request.user.pk), 120, seconds=60)
        data = body(request, ("action", "page", "pack"))
        action = data.get("action")
        if action not in {"home_view", "pricing_view", "mini_pack_open", "mini_pack_select", "checkout_attempt"}:
            raise Problem("Unsupported activity event.", 400)
        page = data.get("page", "")
        pack_id = data.get("pack", "")
        if not isinstance(page, str) or len(page) > 80:
            raise Problem("Invalid activity page.", 400)
        if not isinstance(pack_id, str) or len(pack_id) > 64 or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for ch in pack_id):
            raise Problem("Invalid credit pack reference.", 400)
        web_activity.record(action=action, page=page, pack_id=pack_id, account=request.user, platform="android")
        return ok()

class FeedbackEvent(Private):
    """Accept signed-in Android and web feedback under the authenticated account."""
    def post(self, request):
        authentication.rate_limit("user-feedback:" + str(request.user.pk), 5, seconds=3600)
        data = body(request, ("topic", "rating", "message"))
        topic, rating, message = data.get("topic"), data.get("rating"), data.get("message")
        if topic not in {"bug", "idea", "experience", "other"}:
            raise Problem("Choose a feedback topic.")
        if rating is not None and (isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5):
            raise Problem("Rating must be between 1 and 5.")
        if not isinstance(message, str) or not 8 <= len(message.strip()) <= 2000:
            raise Problem("Feedback must contain 8 to 2,000 characters.")
        from .web_activity import EXCLUDED_EMAILS, record
        if request.user.email.casefold() in EXCLUDED_EMAILS:
            return ok(ignored=True)
        platform = "web" if isinstance(request.auth, dict) and "web_session" in request.auth else "android"
        saved = UserFeedback.objects.create(account=request.user, platform=platform, topic=topic,
            rating=rating, message=message.strip())
        record(action="feedback_submitted", page="feedback", account=request.user, platform=platform)
        return ok(feedback_id=str(saved.pk))

class ContentReports(Private):
    def post(self, request):
        authentication.rate_limit("content-report:" + str(request.user.pk), 20, seconds=3600)
        data = body(request, ("job_id", "shared_asset_id", "reason", "details"))
        reason = data.get("reason")
        details = data.get("details", "")
        if not isinstance(reason, str) or reason not in dict(ContentReport.REASONS):
            raise Problem("Choose a reason for reporting.")
        if not isinstance(details, str) or len(details.strip()) > 1000:
            raise Problem("Report details must be 1,000 characters or fewer.")
        if ("job_id" in data) == ("shared_asset_id" in data):
            raise Problem("Choose one creation to report.")
        try:
            identifier = uuid.UUID(data.get("job_id", data.get("shared_asset_id")))
        except (ValueError, TypeError, AttributeError):
            raise Problem("Invalid creation reference.") from None

        if "job_id" in data:
            job = Job.objects.select_related("output").filter(pk=identifier, account=request.user, state="succeeded",
                output__account=request.user, output__ready=True, output__deleted=False).first()
            asset = job.output if job else None
        else:
            share = CreationShare.objects.select_related("source", "received_asset").filter(recipient=request.user,
                received_asset_id=identifier, received_asset__account=request.user, received_asset__ready=True,
                received_asset__deleted=False, dismissed_at__isnull=True).first()
            asset = share.source if share else None
            job = Job.objects.filter(output=asset, account_id=asset.account_id, state="succeeded").first() if asset else None
        if asset is None or not asset.mime.startswith(("image/", "video/")):
            raise Problem("That creation is unavailable.", 404)
        review_asset = share.received_asset if "shared_asset_id" in data and asset.deleted else asset
        report, _ = ContentReport.objects.get_or_create(reporter=request.user, target_id=asset.pk,
            defaults={"asset": review_asset, "job": job, "reason": reason, "details": details.strip()})
        return ok(report_id=str(report.pk))


def purchase_public(purchase):
    return {"id": str(purchase.pk), "sku": purchase.product_id, "credit_paise": purchase.credit_paise, "state": purchase.state, "consumed": purchase.consumed, "created_at": purchase.created_at}

class VerifyPurchase(Private):
    authentication_classes = [authentication.MotionAuthentication]
    def post(self, request):
        authentication.rate_limit("purchase:" + str(request.user.pk), 10)
        data = body(request, ("sku", "purchase_token"))
        sku, token = data.get("sku"), data.get("purchase_token")
        token_hash = authentication.digest(token) if isinstance(token, str) else ""
        previously_verified = Purchase.objects.filter(token_hash=token_hash).exists() if token_hash else False
        purchase = billing.verify_purchase(request.user, sku, token)
        if not previously_verified and purchase.state == "granted":
            from . import web_activity
            web_activity.record(action="payment_succeeded", page="google-play", pack_id=sku,
                                account=request.user, platform="android")
        return ok(purchase=purchase_public(purchase))

class Purchases(Private):
    def get(self, request):
        return page(request, Purchase.objects.filter(account=request.user), purchase_public)

def subscription_public(subscription):
    return {"product_id": subscription.product_id, "plan": subscription.plan, "state": subscription.state,
            "auto_renewing": subscription.auto_renewing, "expires_at": subscription.expires_at,
            "credits_per_period": 0 if subscription.studio_monthly else billing.SUBSCRIPTIONS[subscription.product_id][1]}

class Entitlement(Private):
    def get(self, request):
        now = timezone.now()
        subscriptions = Subscription.objects.filter(account=request.user).order_by("-updated_at")
        if getattr(request.user, "legacy_flow", False):
            subscriptions = subscriptions.filter(studio_monthly=False)
        active = subscriptions.filter(state__in=("active", "grace", "cancelled"), expires_at__gt=now).first()
        from .video_studio_plans import monthly_checkout
        return ok(enabled=(settings.PLAY_ENABLED and settings.SUBSCRIPTIONS_ENABLED) or monthly_checkout(request.user),
                  plan=active.plan if active else "free", subscription=subscription_public(active) if active else None,
                  subscriptions=[subscription_public(row) for row in subscriptions[:10]])

class VerifySubscription(Private):
    authentication_classes = [authentication.MotionAuthentication]
    def post(self, request):
        authentication.rate_limit("subscription:" + str(request.user.pk), 10)
        data = body(request, ("product_id", "purchase_token"))
        return ok(subscription=subscription_public(billing.verify_subscription(request.user, data.get("product_id"), data.get("purchase_token"))))

class PlayNotifications(Public):
    """Authenticated, retryable subscription and one-time purchase notifications."""
    def post(self, request):
        from .play_notifications import receive
        return receive(request)
