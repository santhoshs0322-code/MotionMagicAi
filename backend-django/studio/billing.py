from datetime import datetime
import logging
from urllib.parse import quote
from cryptography.fernet import Fernet, InvalidToken
from google.auth.exceptions import GoogleAuthError
from requests.exceptions import RequestException
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession
from .models import Product, Purchase, Subscription
from .authentication import digest
from .services import wallet_for_update, entry, expire_monthly
from .errors import Problem

RETIRED_CREDIT_SKUS = frozenset(("motion_topup_500", "motion_credits_500_k7p4"))
log = logging.getLogger(__name__)

def cipher():
    try:
        return Fernet(settings.BILLING_ENCRYPTION_KEY.encode())
    except (ValueError, TypeError, AttributeError):
        log.error("play_configuration_error component=billing_encryption_key")
        raise Problem("Purchase verification is unavailable. Please contact support; do not pay again.", 503) from None

def play_request(sku, token, consume=False):
    if not settings.PLAY_ENABLED:
        raise Problem("Purchases are not enabled.", 503)
    try:
        credentials = service_account.Credentials.from_service_account_file(settings.PLAY_CREDENTIALS_FILE, scopes=["https://www.googleapis.com/auth/androidpublisher"])
    except (OSError, ValueError, GoogleAuthError):
        log.error("play_configuration_error component=service_account")
        raise Problem("Purchase verification is unavailable. Please contact support; do not pay again.", 503) from None
    url = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/" + quote(settings.PLAY_PACKAGE, safe="") + "/purchases/products/" + quote(sku, safe="") + "/tokens/" + quote(token, safe="")
    try:
        with AuthorizedSession(credentials) as session:
            response = session.post(url + ":consume", timeout=15, allow_redirects=False) if consume else session.get(url, timeout=15, allow_redirects=False)
            if response.status_code != 200 and not (consume and response.status_code == 204):
                log.warning("play_api_request_failed operation=%s http_status=%s", "consume" if consume else "verify", response.status_code)
                raise Problem("Google Play could not verify this purchase. Restore purchases later; do not pay again.", 503)
            receipt = {} if consume else response.json()
            if not isinstance(receipt, dict):
                raise ValueError("Invalid receipt")
            return receipt
    except (GoogleAuthError, RequestException, ValueError) as exc:
        log.warning("play_transport_failed operation=%s error_type=%s", "consume" if consume else "verify", type(exc).__name__)
        raise Problem("Google Play verification is pending. Restore purchases later; do not pay again.", 503) from None


def play_subscription_request(token):
    """Read the current subscription state using Play's v2 endpoint."""
    if not settings.PLAY_ENABLED:
        raise Problem("Purchases are not enabled.", 503)
    credentials = service_account.Credentials.from_service_account_file(settings.PLAY_CREDENTIALS_FILE, scopes=["https://www.googleapis.com/auth/androidpublisher"])
    url = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/" + quote(settings.PLAY_PACKAGE, safe="") + "/purchases/subscriptionsv2/tokens/" + quote(token, safe="")
    with AuthorizedSession(credentials) as session:
        response = session.get(url, timeout=15, allow_redirects=False)
        if response.status_code != 200:
            raise Problem("Google Play could not verify this subscription. Retry later.", 503)
        return response.json()

def acknowledge_subscription(product_id, token):
    """Acknowledge server-side so a completed subscription is not refunded by Play."""
    credentials = service_account.Credentials.from_service_account_file(settings.PLAY_CREDENTIALS_FILE, scopes=["https://www.googleapis.com/auth/androidpublisher"])
    base = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/" + quote(settings.PLAY_PACKAGE, safe="")
    url = base + "/purchases/subscriptions/" + quote(product_id, safe="") + "/tokens/" + quote(token, safe="") + ":acknowledge"
    with AuthorizedSession(credentials) as session:
        response = session.post(url, json={}, timeout=15, allow_redirects=False)
        # An already acknowledged purchase is safe. Do not reverse a verified
        # wallet grant merely because a transient acknowledgement retry failed.
        if response.status_code not in (200, 204):
            raise Problem("Google Play could not acknowledge this subscription. Retry later.", 503)

def _time(value):
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

SUBSCRIPTIONS = {
    "motion_creator_monthly": ("creator", 1200),
    "motion_legend_monthly": ("legend", 2400),
}
STATE_MAP = {
    "SUBSCRIPTION_STATE_ACTIVE": "active",
    "SUBSCRIPTION_STATE_IN_GRACE_PERIOD": "grace",
    "SUBSCRIPTION_STATE_CANCELED": "cancelled",
    "SUBSCRIPTION_STATE_ON_HOLD": "on_hold",
    "SUBSCRIPTION_STATE_PAUSED": "on_hold",
    "SUBSCRIPTION_STATE_EXPIRED": "expired",
    "SUBSCRIPTION_STATE_REVOKED": "revoked",
}

def _subscription_details(receipt, product_id):
    lines = receipt.get("lineItems")
    if not isinstance(lines, list):
        raise Problem("Google Play returned an invalid subscription.", 503)
    line = next((row for row in lines if isinstance(row, dict) and row.get("productId") == product_id), None)
    if line is None:
        raise Problem("Subscription product does not match this purchase.", 403)
    identifiers = receipt.get("externalAccountIdentifiers") or {}
    state = STATE_MAP.get(receipt.get("subscriptionState"))
    if state is None:
        raise Problem("Google Play returned an unsupported subscription state.", 503)
    renew = line.get("autoRenewingPlan")
    return state, _time(line.get("expiryTime")), bool(isinstance(renew, dict)), identifiers.get("obfuscatedExternalAccountId"), line.get("latestSuccessfulOrderId") or receipt.get("latestOrderId", "")

def verify_subscription(account, product_id, token):
    from .video_studio_plans import PRODUCTS, monthly_checkout
    if not isinstance(product_id, str) or not isinstance(token, str) or not 10 <= len(token) <= 4096:
        raise Problem("Invalid subscription request.")
    known = Subscription.objects.filter(token_hash=digest(token)).first()
    if known and str(known.account_id) != str(account.pk):
        raise Problem("This subscription belongs to another account.", 403)
    if product_id in PRODUCTS and (known.studio_monthly if known else monthly_checkout(account)):
        return verify_monthly(account, product_id, token)
    if not known and product_id in PRODUCTS and settings.VIDEO_STUDIO_PLAY_MONTHLY:
        raise Problem("Monthly checkout is unavailable for this account.", 403)
    return verify_legacy_subscription(account, product_id, token)


def _monthly_line(receipt, requested, now):
    """Play keeps the old and future items on one token across a deferred change."""
    from .video_studio_plans import PRODUCTS
    lines = receipt.get("lineItems")
    if not isinstance(lines, list) or not all(isinstance(item, dict) for item in lines):
        raise Problem("Invalid Play subscription items.", 503)
    if not any(item.get("productId") == requested for item in lines):
        raise Problem("Subscription product does not match this purchase.", 403)
    if len(lines) == 1:
        return lines[0]
    if len(lines) != 2 or any(item.get("productId") not in PRODUCTS for item in lines):
        raise Problem("Unsupported subscription combination.", 409)
    owned = []
    for item in lines:
        expiry = _time(item.get("expiryTime"))
        if expiry and not timezone.is_naive(expiry) and item.get("latestSuccessfulOrderId"):
            owned.append((expiry, item))
    active = [item for expiry, item in owned if expiry > now]
    if len(active) == 1:
        return active[0]
    if not active and owned and receipt.get("subscriptionState") in (
            "SUBSCRIPTION_STATE_EXPIRED", "SUBSCRIPTION_STATE_ON_HOLD", "SUBSCRIPTION_STATE_PAUSED"):
        return max(owned, key=lambda pair: pair[0])[1]
    raise Problem("Google Play has not confirmed the new billing period yet.", 503)


def verify_monthly(account, product_id, token):
    from .video_studio_plans import PRODUCTS
    started = timezone.now()
    receipt = play_subscription_request(token)
    if receipt.get("subscriptionState") in ("SUBSCRIPTION_STATE_PENDING", "SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED"):
        raise Problem("Payment has not completed. Check Google Play before retrying.", 409)
    line = _monthly_line(receipt, product_id, started)
    product_id = line["productId"]
    state, expiry, _, binding, order = _subscription_details(receipt, product_id)
    if binding != digest(str(account.pk)):
        raise Problem("Subscription account binding is invalid.", 403)
    pending = (line.get("deferredItemReplacement") or {}).get("productId")
    if pending and (pending not in PRODUCTS or pending == product_id):
        raise Problem("Unsupported scheduled plan.", 409)
    renewal = line.get("autoRenewingPlan")
    if (line.get("offerDetails") or {}).get("basePlanId") != "monthly" or not isinstance(renewal, dict):
        raise Problem("Only monthly auto-renewing plans are supported.", 403)
    order = line.get("latestSuccessfulOrderId")
    if not expiry or timezone.is_naive(expiry) or not isinstance(order, str) or not 0 < len(order) <= 200:
        raise Problem("Google Play did not return a valid billing period.", 503)
    linked = receipt.get("linkedPurchaseToken")
    with transaction.atomic():
        wallet_for_update(account)
        rows = Subscription.objects.select_for_update()
        sub = rows.filter(token_hash=digest(token)).first()
        if sub and (not sub.studio_monthly or str(sub.account_id) != str(account.pk)):
            raise Problem("This purchase has already been assigned.", 409)
        if sub and (sub.replaced or (sub.checked_at and sub.checked_at > started)):
            return sub
        if sub and sub.product_id != product_id:
            # Same token transitions only after Play confirms the paid successor.
            prior = next((item for item in receipt["lineItems"] if item.get("productId") == sub.product_id), None)
            prior_expiry = _time(prior.get("expiryTime")) if prior else None
            if (sub.pending_product_id != product_id and
                    (not prior_expiry or timezone.is_naive(prior_expiry) or prior_expiry > started)):
                raise Problem("Unexpected subscription change.", 409)
            if order == sub.latest_order_id:
                raise Problem("Waiting for a new Google Play order.", 503)
        old = None
        if linked:
            old = rows.filter(token_hash=digest(linked)).first()
            if old:
                if str(old.account_id) != str(account.pk) or not old.studio_monthly or linked == token:
                    raise Problem("The previous subscription could not be verified.", 403)
                old.replaced, old.state, old.auto_renewing = True, "expired", False
                old.save()
        source = sub or old
        if sub is None:
            sub = Subscription(account=account, product_id=product_id, plan=PRODUCTS[product_id],
                               token_hash=digest(token), token_encrypted=cipher().encrypt(token.encode()).decode(),
                               studio_monthly=True)
        # A token switch alone must never reset the usage budget.
        if (source and source.product_id == product_id and
                (pending or (source.pending_product_id and expiry == source.expires_at))):
            order = source.latest_order_id
        sub.product_id, sub.plan = product_id, PRODUCTS[product_id]
        sub.pending_product_id = pending or None
        sub.state, sub.expires_at, sub.latest_order_id = state, expiry, order
        sub.auto_renewing = renewal.get("autoRenewEnabled") is True
        sub.checked_at = timezone.now()
        sub.save()
    if (state in ("active", "grace", "cancelled") and expiry > timezone.now()
            and receipt.get("acknowledgementState") != "ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED"):
        acknowledge_subscription(product_id, token)
    return sub


def verify_legacy_subscription(account, product_id, token):
    if product_id not in SUBSCRIPTIONS or not isinstance(token, str) or not 10 <= len(token) <= 4096:
        raise Problem("Invalid subscription request.")
    if not settings.SUBSCRIPTIONS_ENABLED and not Subscription.objects.filter(
        account=account, product_id=product_id, token_hash=digest(token)).exists():
        # Stop new subscriptions while honoring and reconciling earlier buyers.
        raise Problem("New subscriptions are not available.", 503)
    plan, credits = SUBSCRIPTIONS[product_id]
    receipt = play_subscription_request(token)
    state, expires_at, auto_renewing, external_id, order_id = _subscription_details(receipt, product_id)
    if state in ("active", "grace", "cancelled") and expires_at is None:
        raise Problem("Google Play did not provide the subscription period end.", 503)
    if external_id != digest(str(account.pk)):
        raise Problem("Subscription account binding is invalid.", 403)
    if not isinstance(order_id, str) or not order_id or len(order_id) > 200:
        raise Problem("Google Play returned an invalid subscription order.", 503)
    token_hash = digest(token)
    with transaction.atomic():
        wallet = wallet_for_update(account)
        subscription = Subscription.objects.select_for_update().filter(token_hash=token_hash).first()
        if subscription is not None and subscription.account_id != str(account.pk):
            raise Problem("Subscription belongs to another account.", 409)
        if subscription is None:
            subscription = Subscription(account=account, product_id=product_id, token_hash=token_hash,
                token_encrypted=cipher().encrypt(token.encode()).decode(), plan=plan, last_grant_key=None)
        elif subscription.studio_monthly or subscription.product_id != product_id:
            raise Problem("Subscription product does not match this purchase.", 409)
        subscription.state = state
        subscription.expires_at = expires_at
        subscription.auto_renewing = auto_renewing
        subscription.latest_order_id = order_id
        subscription.checked_at = timezone.now()
        # An order ID is immutable for the payment period.  This makes retries,
        # app reinstalls and delivery duplicates unable to double grant credits.
        legacy_key = f"subscription:{token_hash}:{order_id}"
        grant_key = legacy_key if subscription.last_grant_key == legacy_key else f"subscription:{digest(token_hash + ':' + order_id)}"
        grantable = state in ("active", "grace", "cancelled") and expires_at > timezone.now()
        if grantable and subscription.last_grant_key != grant_key:
            expire_monthly(wallet, force=True)
            wallet.monthly_period_key = grant_key
            wallet.monthly_expires_at = expires_at
            wallet.save(update_fields=["monthly_period_key", "monthly_expires_at"])
            entry(wallet, "subscription", grant_key, balance_delta=credits, monthly_balance_delta=credits)
            subscription.last_grant_key = grant_key
        elif grantable and subscription.last_grant_key == grant_key and wallet.monthly_period_key == grant_key and expires_at != wallet.monthly_expires_at:
            wallet.monthly_expires_at = expires_at
            wallet.save(update_fields=["monthly_expires_at"])
        elif state in ("on_hold", "expired", "revoked") and wallet.monthly_period_key == subscription.last_grant_key:
            expire_monthly(wallet, force=True)
        subscription.save()
    try:
        acknowledge_subscription(product_id, token)
    except Problem:
        # A future app launch / RTDN retry calls verification again. The grant
        # key is idempotent, so retrying acknowledgement cannot add credits.
        pass
    return subscription

def reconcile_subscription(subscription):
    """Refresh a known subscription after a Play RTDN or app recovery."""
    token = cipher().decrypt(subscription.token_encrypted.encode()).decode()
    return verify_subscription(subscription.account, subscription.product_id, token)

def verify_purchase(account, sku, token):
    if not settings.PLAY_ENABLED:
        raise Problem("Purchases are not enabled.", 503)
    if not isinstance(token, str) or not 10 <= len(token) <= 4096 or not isinstance(sku, str):
        raise Problem("Invalid purchase request.")
    existing = Purchase.objects.filter(token_hash=digest(token)).first()
    if existing:
        if existing.account_id != str(account.pk) or existing.product_id != sku:
            raise Problem("Purchase belongs to another account or product.", 409)
        # Still verify current store state; a previously credited purchase can be refunded.
        reconcile_purchase(existing)
        existing.refresh_from_db()
        return existing
    try:
        # Retiring a product must not strand a legitimate completed/pending payment
        # from an older app. These receipts still need full Google verification.
        product = Product.objects.get(Q(enabled=True) | Q(pk__in=RETIRED_CREDIT_SKUS), pk=sku, credit_paise__gt=0)
    except Product.DoesNotExist:
        raise Problem("Product is unavailable.", 404) from None
    receipt = play_request(sku, token)
    if receipt.get("purchaseState") == 2:
        raise Problem("Purchase is pending. No credits have been granted.", 409)
    if receipt.get("purchaseState") != 0 or receipt.get("consumptionState") != 0 or receipt.get("quantity", 1) != 1:
        raise Problem("Purchase is cancelled, consumed or has an unsupported quantity.", 409)
    if receipt.get("obfuscatedExternalAccountId") != digest(str(account.pk)) or receipt.get("productId", sku) != sku:
        raise Problem("Purchase account binding is invalid.", 403)
    order = receipt.get("orderId")
    if not isinstance(order, str) or not 1 <= len(order) <= 200:
        raise Problem("Store returned an invalid order.", 503)
    with transaction.atomic():
        wallet = wallet_for_update(account)
        duplicate = Purchase.objects.filter(token_hash=digest(token)).first()
        if duplicate:
            if duplicate.account_id != str(account.pk) or duplicate.product_id != sku:
                raise Problem("Purchase is already assigned.", 409)
            return duplicate
        purchase = Purchase.objects.create(account=account, product=product, token_hash=digest(token), token_encrypted=cipher().encrypt(token.encode()).decode(), order_id=order, credit_paise=product.credit_paise, checked_at=timezone.now())
        entry(wallet, "purchase", f"purchase:{purchase.pk}:grant", balance_delta=product.credit_paise,
              topup_balance_delta=product.credit_paise)
    # Credits commit before consume. Failed consumption retries never grant again.
    try:
        play_request(sku, token, consume=True)
        Purchase.objects.filter(pk=purchase.pk).update(consumed=True)
        purchase.consumed = True
    except Problem:
        log.warning("play_consumption_pending purchase_id=%s", purchase.pk)
    return purchase

def reconcile_purchase(purchase):
    try:
        token = cipher().decrypt(purchase.token_encrypted.encode()).decode()
    except (InvalidToken, UnicodeError):
        log.error("play_configuration_error component=saved_purchase_key purchase_id=%s", purchase.pk)
        raise Problem("Purchase recovery is unavailable. Please contact support; do not pay again.", 503) from None
    receipt = play_request(purchase.product_id, token)
    state = receipt.get("purchaseState")
    if state == 1:
        with transaction.atomic():
            wallet = wallet_for_update(purchase.account)
            current = Purchase.objects.select_for_update().get(pk=purchase.pk)
            if current.state != "refunded":
                entry(wallet, "refund", f"purchase:{current.pk}:refund", balance_delta=-current.credit_paise,
                      topup_balance_delta=-current.credit_paise)
                current.state = "refunded"
                current.checked_at = timezone.now()
                current.save(update_fields=["state", "checked_at"])
    elif state == 0:
        consumed = receipt.get("consumptionState") == 1
        if not consumed:
            try:
                play_request(purchase.product_id, token, consume=True)
                consumed = True
            except Problem:
                # The receipt was verified and its credits were already granted.
                # Keep consumption recoverable without reporting that grant as a
                # failed payment or minting another credit entry.
                log.warning("play_consumption_pending purchase_id=%s", purchase.pk)
        updates = {"checked_at": timezone.now()}
        if consumed:
            updates["consumed"] = True
        Purchase.objects.filter(pk=purchase.pk).update(**updates)
    else:
        raise Problem("Store purchase state is unresolved.", 503)
