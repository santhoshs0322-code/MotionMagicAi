"""Shared Android/web soft deletion. Recovery tokens never authorize application APIs."""
from datetime import timedelta
import secrets

from django.core import signing
from django.db import transaction
from django.utils import timezone
from rest_framework.response import Response

from .errors import Problem
from .models import Account, AccountLifecycleEvent, Job, RefreshSession, WebSession

RECOVERY_DAYS = 30
CHALLENGE_SECONDS = 600
SALT = "motionmagic-account-restore-v1"


def deadline(account):
    return account.deleted_at + timedelta(days=RECOVERY_DAYS) if account.deleted_at else None


def can_restore(account):
    return bool(account.deleted_at and not account.is_active and
                (timezone.now() < deadline(account) or account.allow_late_restore))


def blocked_response(account, channel, binding=""):
    """Call only after verified Google identity, under the account row lock."""
    if not account.deleted_at:
        if not account.is_active:
            raise Problem("Account is disabled. Contact support.", 403)
        return None
    if not can_restore(account):
        return Response({"ok": False, "code": "account_deleted", "message":
            "This account's 30-day recovery period has ended. Use a different Google account to create a new account, or contact support."}, status=403)
    token = signing.dumps({"account": str(account.pk), "ver": account.token_version,
        "deleted_at": account.deleted_at.isoformat(), "channel": channel, "binding": binding}, salt=SALT)
    return Response({"ok": False, "code": "account_restore_required", "message":
        "This account was marked for deletion. Restore it to access your existing credits and projects.",
        "restore_token": token, "deleted_at": account.deleted_at.isoformat(),
        "recovery_deadline": deadline(account).isoformat(), "late_restore_allowed": account.allow_late_restore,
        "challenge_seconds": CHALLENGE_SECONDS}, status=409)


def lock_active(account):
    saved = Account.objects.select_for_update().get(pk=account.pk)
    if not saved.is_active or saved.deleted_at or saved.token_version != account.token_version:
        raise Problem("Your account is no longer active. Sign in again.", 401)
    return saved


@transaction.atomic
def request_deletion(account, channel):
    from . import services
    saved = lock_active(account)
    saved.deleted_at = timezone.now()
    saved.allow_late_restore = False
    saved.is_active = False
    saved.token_version += 1
    saved.save(update_fields=["deleted_at", "allow_late_restore", "is_active", "token_version"])
    RefreshSession.objects.filter(account=saved, revoked_at__isnull=True).update(revoked_at=saved.deleted_at)
    WebSession.objects.filter(account=saved).delete()
    # Existing provider work is reconciled normally. Cancel only work not yet submitted.
    for identifier in Job.objects.filter(account=saved, state="queued").values_list("pk", flat=True):
        try:
            services.cancel_job(saved, identifier)
        except Problem as exc:
            if exc.status_code != 409:
                raise
    AccountLifecycleEvent.objects.create(account=saved, kind="deleted", channel=channel)
    return saved


@transaction.atomic
def restore(token, channel, binding=""):
    from . import authentication
    if not isinstance(token, str) or not 20 <= len(token) <= 4096:
        raise Problem("Sign in with Google again to restore your account.", 401)
    try:
        data = signing.loads(token, salt=SALT, max_age=CHALLENGE_SECONDS)
        if data["channel"] != channel or not secrets.compare_digest(data.get("binding", ""), binding):
            raise ValueError()
        # Only a valid signed challenge can create a rate-limit key. Different
        # challenges for the same account share one bounded recovery allowance.
        authentication.rate_limit("account-restore:" + str(data["account"]), 5)
        saved = Account.objects.select_for_update().get(pk=data["account"])
        if not saved.deleted_at or data["ver"] != saved.token_version or data["deleted_at"] != saved.deleted_at.isoformat():
            raise ValueError()
    except (signing.BadSignature, ValueError, KeyError, TypeError, Account.DoesNotExist):
        raise Problem("This restore request has expired or was already used. Sign in with Google again.", 401) from None
    if not can_restore(saved):
        raise Problem("The recovery period has ended. Contact support for help.", 403)
    saved.deleted_at = None
    saved.allow_late_restore = False
    saved.restored_at = timezone.now()
    saved.is_active = True
    saved.token_version += 1
    saved.save(update_fields=["deleted_at", "allow_late_restore", "restored_at", "is_active", "token_version"])
    AccountLifecycleEvent.objects.create(account=saved, kind="restored", channel=channel)
    return saved
