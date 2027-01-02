import hashlib
import time
import uuid
import threading
import secrets
from datetime import timedelta
import jwt
import requests
from cachecontrol import CacheControl
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from .models import Account, Revocation, RefreshSession
from .errors import Problem

class CertificateRequest(Request):
    def __call__(self, *args, **kwargs):
        kwargs["timeout"] = 5
        return super().__call__(*args, **kwargs)
_google_local = threading.local()

def google_request():
    request = getattr(_google_local, "request", None)
    if request is None:
        # Cache Google certificates per worker thread without sharing requests.Session across threads.
        request = CertificateRequest(session=CacheControl(requests.Session()))
        _google_local.request = request
    return request

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def account_public(account):
    return {"id": str(account.pk), "email": account.email, "name": account.name, "picture": account.picture}

def lock_active(account):
    """Call inside a transaction before creating new work, never during settlement."""
    current = Account.objects.select_for_update().get(pk=account.pk)
    if not current.is_active or getattr(current, "deleted_at", None) or current.token_version != account.token_version:
        raise Problem("Your account is no longer active. Sign in again.", 401)
    current.legacy_flow = getattr(account, "legacy_flow", False)
    return current

def issue_token(account):
    now = int(time.time())
    return jwt.encode({"iss": "motionmagic-ai", "aud": "motionmagic", "appId": "motionmagic", "sub": str(account.pk), "iat": now, "exp": now + settings.SESSION_SECONDS, "jti": str(uuid.uuid4()), "ver": account.token_version}, settings.JWT_SECRET, algorithm="HS256")

def issue_refresh(account, expires_at=None):
    token = secrets.token_urlsafe(48)
    RefreshSession.objects.create(token_hash=digest(token), account=account, token_version=account.token_version,
        expires_at=expires_at or timezone.now() + timedelta(days=settings.REFRESH_DAYS))
    return token

def rotate_refresh(token):
    if not isinstance(token, str) or not 40 <= len(token) <= 256:
        raise Problem("Invalid saved session.", 401)
    with transaction.atomic():
        account_id = RefreshSession.objects.filter(token_hash=digest(token)).values_list("account_id", flat=True).first()
        account = Account.objects.select_for_update().filter(pk=account_id).first() if account_id else None
        saved = RefreshSession.objects.select_for_update().filter(token_hash=digest(token)).first()
        if saved is None or account is None or saved.revoked_at is not None or saved.expires_at <= timezone.now() or not account.is_active or getattr(account, "deleted_at", None) or saved.token_version != account.token_version:
            raise Problem("Saved session expired. Sign in again.", 401)
        saved.revoked_at = timezone.now()
        saved.save(update_fields=["revoked_at"])
        new_token = issue_refresh(account, saved.expires_at)
        return account, new_token

def verify_google(token):
    # Cache Google's certificate responses with their HTTP cache policy; still verify each JWT.
    profile = id_token.verify_oauth2_token(token, google_request(), settings.GOOGLE_CLIENT_ID)
    if profile.get("email_verified") is not True or not isinstance(profile.get("sub"), str) or not profile["sub"] or len(profile["sub"]) > 255:
        raise ValueError("Unverified account")
    if not isinstance(profile.get("email"), str) or not 1 <= len(profile["email"]) <= 320:
        raise ValueError("Invalid email")
    return profile

class MotionAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"
    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        try:
            if not header.startswith("Bearer ") or len(header) > 4103:
                raise ValueError()
            claims = jwt.decode(header[7:], settings.JWT_SECRET, algorithms=["HS256"], issuer="motionmagic-ai", audience="motionmagic", options={"require": ["exp", "iat", "jti", "sub", "appId", "ver"]})
            if claims["appId"] != "motionmagic" or not isinstance(claims["jti"], str) or not 1 <= len(claims["jti"]) <= 128:
                raise ValueError()
            revocation_key = "motion:revoked:" + digest(claims["jti"])
            revoked = cache.get(revocation_key)
            if revoked is None:
                revoked = Revocation.objects.filter(pk=digest(claims["jti"])).exists()
                cache.add(revocation_key, revoked, 30)
            if revoked:
                raise ValueError()
            # One indexed lookup keeps deletion/disable decisions authoritative across
            # workers. A cached profile must never authorize a deleted account.
            account = Account.objects.get(pk=claims["sub"], is_active=True, token_version=claims["ver"])
            if getattr(account, "deleted_at", None):
                raise ValueError()
        except (jwt.PyJWTError, ValueError, KeyError, Account.DoesNotExist):
            raise AuthenticationFailed("Invalid or expired session. Sign in again.") from None
        # Request-local client capability only. Never use this as proof of entitlement.
        account.legacy_flow = request.headers.get("X-Motion-Flow") != "studio-monthly-v1"
        return account, claims

def rate_limit(key, limit, seconds=60):
    key = "motion:limit:" + digest(key)
    try:
        if cache.add(key, 1, timeout=seconds):
            return
        if cache.incr(key) > limit:
            raise Problem("Too many requests. Retry shortly.", 429, wait=seconds)
    except Problem:
        raise
    except Exception:
        # No per-process fallback that would bypass limits across replicas.
        raise Problem("Rate limiter temporarily unavailable.", 503, wait=30) from None
