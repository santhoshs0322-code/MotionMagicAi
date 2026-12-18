"""Razorpay-only web checkout. Android billing is implemented separately."""
import hashlib
import hmac
import json
import re
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import services
from .errors import Problem
from .models import CashEntry, WebCreditPack, WebPayment
from . import web_activity

API = "https://api.razorpay.com/v1"


def money(paise):
    return f"{Decimal(paise) / 100:.2f}"


def require_config(sales=False):
    if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
        raise Problem("Razorpay web checkout is not configured yet.", 503)
    if sales and (not settings.WEB_ENABLED or not settings.RAZORPAY_ENABLED):
        raise Problem("Web payments are not enabled yet.", 503)
    if sales and settings.RAZORPAY_MODE == "live" and not settings.RAZORPAY_ALLOW_LIVE:
        raise Problem("Live Razorpay payments are not enabled.", 503)
    if sales:
        value = settings.WEB_PUBLIC_URL or settings.CURRENT_SITE_URL
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise Problem("Configure the HTTPS web payment origin.", 503)


def _request(method, path, payload=None):
    require_config()
    try:
        response = requests.request(method, API + path, json=payload, auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET), timeout=(3, 12), allow_redirects=False)
        if response.status_code >= 400:
            raise ValueError("gateway rejected request")
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("invalid response")
        return data
    except Exception:
        raise Problem("Razorpay is temporarily unavailable. No credits were added.", 503) from None


def public(order):
    return dict(id=str(order.pk), provider=order.provider, pack=order.pack_id, credits=order.credits,
        amount_paise=order.amount_paise, currency="INR", state=order.state,
        test=order.mode == "test", refunded_paise=order.refunded_paise,
        created_at=order.created_at, expired=order.expires_at <= timezone.now(),
        checkout_url=None, razorpay_order_id=order.razorpay_order_id)


def _create_gateway_order(row):
    result = _request("POST", "/orders", {
        "amount": row.amount_paise, "currency": "INR", "receipt": row.pk.hex,
        "notes": {"motionmagic_payment_id": row.pk.hex, "account_id": row.account_id, "pack_id": row.pack_id},
    })
    gateway_id = result.get("id")
    if not isinstance(gateway_id, str) or not re.fullmatch(r"order_[A-Za-z0-9]+", gateway_id) or result.get("amount") != row.amount_paise or result.get("currency") != "INR":
        raise Problem("Razorpay returned an invalid order. Retry in a moment.", 503)
    row.razorpay_order_id = gateway_id
    row.save(update_fields=["razorpay_order_id"])


def create_order(account, data):
    require_config(sales=True)
    if not isinstance(data, dict) or set(data) != {"pack", "request_key", "phone"}:
        raise Problem("Choose a credit pack and enter your phone number. Prices are set by the server.")
    key, phone = data["request_key"], data["phone"]
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", key) or not isinstance(phone, str) or not re.fullmatch(r"\+?[0-9]{10,15}", phone):
        raise Problem("Enter a valid purchase request and phone number.")
    pack = WebCreditPack.objects.filter(pk=data["pack"], enabled=True, amount_paise__gt=0).first()
    if not pack or pack.pk == "web-sandbox-test":
        raise Problem("This web credit pack is not available.", 409)
    try:
        with transaction.atomic():
            from .authentication import lock_active
            account = lock_active(account)
            row, created = WebPayment.objects.get_or_create(account=account, request_key=key, defaults={
                "pack": pack, "provider": "razorpay", "amount_paise": pack.amount_paise,
                "credits": pack.credits, "mode": settings.RAZORPAY_MODE,
                "firstname": (account.name.split()[0] if account.name.strip() else "Creator")[:60],
                "email": account.email, "phone": phone,
                "expires_at": timezone.now() + timedelta(minutes=30),
            })
            row = WebPayment.objects.select_for_update().select_related("account", "pack").get(pk=row.pk)
            if row.provider != "razorpay" or row.pack_id != pack.pk or row.phone != phone:
                raise Problem("This purchase request is already linked to different checkout details. Start again.", 409)
            if row.state != "pending" or row.expires_at <= timezone.now():
                raise Problem("This checkout expired or is already complete. Start a new purchase.", 409)
            if not row.razorpay_order_id:
                _create_gateway_order(row)
            return row
    except IntegrityError:
        row = WebPayment.objects.filter(account=account, request_key=key).first()
        if row and row.provider == "razorpay" and row.razorpay_order_id:
            return row
        raise Problem("Purchase request conflict. Retry with a new checkout.", 409) from None


def checkout_options(order):
    require_config(sales=True)
    if order.provider != "razorpay" or not order.razorpay_order_id or order.state != "pending" or order.expires_at <= timezone.now():
        raise Problem("Checkout expired or already completed. Return to your credit packs.", 409)
    return {"key": settings.RAZORPAY_KEY_ID, "order_id": order.razorpay_order_id,
        "amount": order.amount_paise, "currency": "INR", "name": "MotionMagic AI",
        "description": f"{order.credits:,} AI credits", "prefill": {"name": order.firstname, "email": order.email, "contact": order.phone},
        "theme": {"color": "#8428ef"}}


def _captured_payment(order, payment_id):
    if not isinstance(payment_id, str) or not re.fullmatch(r"pay_[A-Za-z0-9]+", payment_id):
        raise Problem("Razorpay payment reference is invalid.", 400)
    payment = _request("GET", "/payments/" + payment_id)
    if (payment.get("id") != payment_id or payment.get("order_id") != order.razorpay_order_id
        or payment.get("status") != "captured" or payment.get("amount") != order.amount_paise
        or payment.get("currency") != "INR"):
        raise Problem("Payment is not captured or does not match this order yet.", 409)
    return payment


def _grant_captured(order, payment):
    payment_id = payment["id"]
    now = timezone.now()
    with transaction.atomic():
        saved = WebPayment.objects.select_for_update().select_related("account").get(pk=order.pk)
        if saved.provider != "razorpay" or saved.razorpay_order_id != payment.get("order_id"):
            raise Problem("Payment order does not match.", 409)
        if saved.payment_id and saved.payment_id != payment_id:
            raise Problem("A different payment is already attached to this order.", 409)
        if WebPayment.objects.filter(mode=saved.mode, payment_id=payment_id).exclude(pk=saved.pk).exists():
            raise Problem("This payment has already been used.", 409)
        wallet = services.wallet_for_update(saved.account)
        newly_paid = saved.paid_at is None
        if not saved.paid_at and saved.mode == "live":
            services.entry(wallet, "purchase", f"razorpay:{saved.pk}", balance_delta=saved.credits, topup_balance_delta=saved.credits)
            CashEntry.objects.get_or_create(reference=f"razorpay:receipt:{saved.pk}", defaults=dict(account=saved.account,
                occurred_at=now, kind="receipt", amount_paise=saved.amount_paise, note="Razorpay verified web credit purchase; fees/taxes require statement reconciliation."))
        saved.payment_id = payment_id
        saved.paid_at = saved.paid_at or now
        saved.state = "paid"
        saved.check_after = now + timedelta(days=3650)
        saved.save(update_fields=["payment_id", "paid_at", "state", "check_after"])
        if newly_paid:
            transaction.on_commit(lambda: web_activity.record(
                action="payment_succeeded", page="checkout", pack_id=saved.pack_id, account=saved.account
            ))
        return saved


def verify_checkout(account, identifier, data):
    order = WebPayment.objects.filter(pk=identifier, account=account, provider="razorpay").first()
    if not order:
        raise Problem("Order not found.", 404)
    if order.state == "paid":
        return order
    payment_id, returned_order_id, signature = (data.get("razorpay_payment_id"), data.get("razorpay_order_id"), data.get("razorpay_signature")) if isinstance(data, dict) else (None, None, None)
    if returned_order_id != order.razorpay_order_id or not isinstance(signature, str):
        raise Problem("Razorpay checkout response does not match this order.", 400)
    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(), f"{order.razorpay_order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise Problem("Razorpay payment signature could not be verified.", 400)
    return _grant_captured(order, _captured_payment(order, payment_id))


def reconcile(order):
    if order.provider != "razorpay" or not order.razorpay_order_id:
        return order
    if order.state == "paid":
        return order
    result = _request("GET", "/orders/" + order.razorpay_order_id + "/payments")
    payments = result.get("items", [])
    if isinstance(payments, list):
        for item in payments:
            if isinstance(item, dict) and item.get("status") == "captured":
                return _grant_captured(order, _captured_payment(order, item.get("id")))
    WebPayment.objects.filter(pk=order.pk, state="pending").update(check_after=timezone.now() + timedelta(minutes=2))
    return WebPayment.objects.get(pk=order.pk)


def process_webhook(raw_body, signature):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret:
        raise Problem("Razorpay webhook is not configured.", 503)
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(signature, expected):
        raise Problem("Invalid Razorpay webhook signature.", 400)
    try:
        event = json.loads(raw_body)
    except (ValueError, TypeError):
        raise Problem("Invalid Razorpay webhook payload.", 400) from None
    kind = event.get("event")
    if kind == "payment.captured":
        payment = event.get("payload", {}).get("payment", {}).get("entity", {})
        gateway_order_id = payment.get("order_id")
        order = WebPayment.objects.filter(provider="razorpay", razorpay_order_id=gateway_order_id).first()
        if not order:
            return False
        _grant_captured(order, _captured_payment(order, payment.get("id")))
    elif kind == "payment.failed":
        payment = event.get("payload", {}).get("payment", {}).get("entity", {})
        WebPayment.objects.filter(provider="razorpay", razorpay_order_id=payment.get("order_id"), state="pending", paid_at__isnull=True).update(check_after=timezone.now() + timedelta(minutes=2))
    elif kind == "refund.processed":
        refund = event.get("payload", {}).get("refund", {}).get("entity", {})
        refund_id = refund.get("id")
        payment_id = refund.get("payment_id")
        if not isinstance(refund_id, str) or not re.fullmatch(r"rfnd_[A-Za-z0-9]+", refund_id):
            raise Problem("Razorpay refund reference is invalid.", 400)
        verified = _request("GET", "/refunds/" + refund_id)
        if verified.get("id") != refund_id or verified.get("payment_id") != payment_id or verified.get("status") not in ("processed", "speed_processed") or verified.get("currency") != "INR" or not isinstance(verified.get("amount"), int) or verified["amount"] <= 0:
            raise Problem("Razorpay refund is not verified yet.", 503)
        with transaction.atomic():
            saved = WebPayment.objects.select_for_update().filter(provider="razorpay", payment_id=payment_id).first()
            if not saved:
                return True
            if saved.mode != "live":
                return True
            reference = f"razorpay:refund:{refund_id}"
            if CashEntry.objects.filter(reference=reference).exists():
                return True
            total = saved.refunded_paise + verified["amount"]
            if total > saved.amount_paise:
                raise Problem("Verified refunds exceed the original payment.", 409)
            revoked = (saved.credits * total + saved.amount_paise - 1) // saved.amount_paise
            if saved.mode == "live":
                wallet = services.wallet_for_update(saved.account)
                services.entry(wallet, "refund", reference, balance_delta=-(revoked - saved.revoked_credits), topup_balance_delta=-(revoked - saved.revoked_credits))
                CashEntry.objects.create(reference=reference, account=saved.account, occurred_at=timezone.now(), kind="refund", amount_paise=verified["amount"], note="Razorpay verified refund.")
            saved.refunded_paise = total
            saved.revoked_credits = revoked
            saved.state = "refunded" if total == saved.amount_paise else "paid"
            saved.save(update_fields=["refunded_paise", "revoked_credits", "state"])
    return True
