"""Authenticated RTDN hints; Google verification remains the financial authority."""
import base64
import json
import logging
import re

from django.conf import settings
from django.core.cache import cache
from rest_framework.response import Response

from . import authentication, billing
from .errors import Problem
from .models import Purchase, Subscription

log = logging.getLogger(__name__)


def receive(request):
    if not settings.PLAY_PUBSUB_AUDIENCE:
        raise Problem('Play notifications are not configured.', 404)
    bearer = request.headers.get('Authorization', '')
    if not bearer.startswith('Bearer ') or not 20 <= len(bearer) <= 10000:
        raise Problem('Missing Google Pub/Sub identity.', 401)
    try:
        claims = billing_claims(bearer[7:])
        if not settings.PLAY_PUBSUB_SERVICE_ACCOUNT or claims.get('email') != settings.PLAY_PUBSUB_SERVICE_ACCOUNT or claims.get('email_verified') is not True:
            raise ValueError()
    except Exception as error:
        log.warning('play_rtdn_identity_rejected error_type=%s', type(error).__name__)
        raise Problem('Invalid Google Pub/Sub identity.', 401) from None
    try:
        data = request.data
        message = data.get('message') if isinstance(data, dict) else None
        if not isinstance(message, dict):
            raise ValueError()
        message_id, encoded = message.get('messageId'), message.get('data')
        if not isinstance(message_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', message_id) or not isinstance(encoded, str) or not 1 <= len(encoded) <= 24000:
            raise ValueError()
        event = json.loads(base64.b64decode(encoded, validate=True).decode('utf-8'))
        if not isinstance(event, dict) or not settings.PLAY_PACKAGE or event.get('packageName') != settings.PLAY_PACKAGE:
            raise ValueError()
        kinds = [name for name in ('subscriptionNotification', 'oneTimeProductNotification', 'voidedPurchaseNotification', 'pendingRefundReviewNotification', 'testNotification') if name in event]
        if len(kinds) != 1 or not isinstance(event[kinds[0]], dict):
            raise ValueError()
        kind, notice = kinds[0], event[kinds[0]]
        token = notice.get('purchaseToken')
        if kind not in ('testNotification', 'pendingRefundReviewNotification') and (not isinstance(token, str) or not 10 <= len(token) <= 4096):
            raise ValueError()
    except Exception as error:
        log.warning('play_rtdn_payload_rejected error_type=%s', type(error).__name__)
        raise Problem('Invalid Google Play notification.', 400) from None
    done = 'motion:play-rtdn:done:' + authentication.digest(message_id)
    try:
        if cache.get(done):
            return Response(status=204)
        # Each underlying grant/refund has its own transactional idempotency key.
        # Concurrent deliveries may verify twice, but cannot credit/refund twice.
        if kind in ('subscriptionNotification', 'voidedPurchaseNotification'):
            subscription = Subscription.objects.filter(token_hash=authentication.digest(token)).first()
            if subscription:
                billing.reconcile_subscription(subscription)
            elif kind == "subscriptionNotification" and notice.get("notificationType") == 4:
                # The purchase callback can be lost if the app closes during checkout.
                from .models import Account
                from .video_studio_plans import PRODUCTS, monthly_checkout
                if settings.VIDEO_STUDIO_PLAY_MONTHLY:
                    receipt = billing.play_subscription_request(token)
                    binding = (receipt.get("externalAccountIdentifiers") or {}).get("obfuscatedExternalAccountId")
                    product = next((line.get("productId") for line in receipt.get("lineItems", [])
                                    if line.get("productId") in PRODUCTS), None)
                    if binding and product:
                        from django.db.models.functions import Lower
                        testers = Account.objects.filter(is_active=True).annotate(normalized=Lower("email"))
                        for account in testers.filter(normalized__in=settings.VIDEO_STUDIO_TESTER_EMAILS):
                            if authentication.digest(str(account.pk)) == binding and monthly_checkout(account):
                                billing.verify_subscription(account, product, token)
                                break
        if kind in ('oneTimeProductNotification', 'voidedPurchaseNotification'):
            purchase = Purchase.objects.filter(token_hash=authentication.digest(token)).first()
            if purchase:
                billing.reconcile_purchase(purchase)
        # Mark complete only AFTER verification commits. On any failure, Pub/Sub
        # receives a retryable response and this message remains eligible.
        cache.set(done, True, 7 * 86400)
    except Exception as error:
        log.warning('play_rtdn_processing_delayed error_type=%s', type(error).__name__)
        raise Problem('Payment notification verification is pending. Retry shortly.', 503, wait=30) from None
    return Response(status=204)


def billing_claims(token):
    from google.oauth2 import id_token
    return id_token.verify_oauth2_token(token, authentication.google_request(), settings.PLAY_PUBSUB_AUDIENCE)
