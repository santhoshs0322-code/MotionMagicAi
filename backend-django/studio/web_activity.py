"""Five-day web funnel events stored in Redis keys with native expirations."""
import hashlib
import hmac
import json
import logging
import math
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

from django.conf import settings
from django.utils import timezone
from django_redis import get_redis_connection

from . import authentication
from .models import WebSession

logger = logging.getLogger(__name__)
COOKIE = "motion_activity"
TTL_DAYS = 5
TTL_SECONDS = TTL_DAYS * 24 * 60 * 60
ALLOWED_CLIENT_ACTIONS = {"mini_pack_open", "mini_pack_select", "pricing_pack_select"}
ACTION_LABELS = {
    "home_view": "Home page visit",
    "pricing_view": "Pricing page visit",
    "mini_pack_open": "Mini pack opened",
    "mini_pack_select": "Mini pack selected",
    "pricing_pack_select": "Pricing pack selected",
    "checkout_attempt": "Payment attempted",
    "payment_succeeded": "Payment succeeded",
}
GROUPS = {
    "home": ("Home page visits", ("home_view",)),
    "pricing": ("Pricing page visits", ("pricing_view",)),
    "mini": ("Mini pack activity", ("mini_pack_open", "mini_pack_select")),
    "checkout": ("Payment attempts", ("pricing_pack_select", "checkout_attempt")),
    "paid": ("Successful payments", ("payment_succeeded",)),
}
ALL_ACTIONS = tuple(ACTION_LABELS)
# Keep the existing web Redis keys so current five-day history remains visible;
# Android gets parallel indexes in the same namespace.
PREFIX = "motion:web-activity:v1"


def _redis():
    return get_redis_connection("default")


def _text(value):
    return value.decode("utf-8") if isinstance(value, bytes) else value


def _visitor_hash(token):
    return hmac.new(settings.SECRET_KEY.encode(), ("web-activity:" + token).encode(), hashlib.sha256).hexdigest()


def _account_from_session(request):
    token = request.COOKIES.get(settings.WEB_SESSION_COOKIE, "")
    if len(token) != 66 or not token.startswith("w_"):
        return None
    session = WebSession.objects.select_related("account").filter(
        pk=authentication.digest(token), expires_at__gt=timezone.now()
    ).first()
    if not session:
        return None
    account = session.account
    if not account.is_active or account.deleted_at or session.token_version != account.token_version:
        return None
    return account


def _event_key(event_id):
    return f"{PREFIX}:event:{event_id}"


def _event_index(action, platform="web"):
    return f"{PREFIX}:events:{action}" if platform == "web" else f"{PREFIX}:events:{platform}:{action}"


def _people_index(group, platform="web"):
    return f"{PREFIX}:people:{group}" if platform == "web" else f"{PREFIX}:people:{platform}:{group}"


def _visitor_index(visitor_hash):
    return f"{PREFIX}:visitor:{visitor_hash}"


def _prune(client, cutoff, force=False):
    if not force and not client.set(f"{PREFIX}:prune-lock", "1", ex=3600, nx=True):
        return
    pipe = client.pipeline(transaction=True)
    for platform in ("web", "android"):
        for action in ALL_ACTIONS:
            pipe.zremrangebyscore(_event_index(action, platform), "-inf", cutoff)
        all_events = f"{PREFIX}:events:all" if platform == "web" else f"{PREFIX}:events:android:all"
        pipe.zremrangebyscore(all_events, "-inf", cutoff)
        for group in GROUPS:
            pipe.zremrangebyscore(_people_index(group, platform), "-inf", cutoff)
    pipe.execute()


def record(request=None, action="", page="", pack_id="", account=None, platform="web"):
    """Store one allowlisted event; identity is derived from the signed session or guest cookie."""
    if action not in ACTION_LABELS or platform not in ("web", "android"):
        return None
    request = getattr(request, "_request", request)
    if account is None and request is not None:
        account = _account_from_session(request)
    token = request.COOKIES.get(COOKIE, "") if request is not None else ""
    if len(token) != 32 or any(ch not in "0123456789abcdef" for ch in token):
        token = uuid.uuid4().hex if request is not None and account is None else ""
        if token:
            request._motion_activity_cookie = token
    visitor_hash = _visitor_hash(token) if token else _visitor_hash("account:" + str(account.pk))
    now = timezone.now()
    score = now.timestamp()
    cutoff = score - TTL_SECONDS
    event_id = uuid.uuid4().hex
    identity = f"u:{account.pk}" if account is not None else f"g:{visitor_hash}"
    group_keys = [key for key, (_, actions) in GROUPS.items() if action in actions]
    row = {
        "id": event_id,
        "created_at": now.isoformat(),
        "action": action,
        "platform": platform,
        "page": page[:80],
        "pack_id": pack_id[:64],
        "account_id": str(account.pk) if account is not None else "",
        "email": account.email if account is not None else "",
        "visitor_hash": visitor_hash,
        "identity": identity,
    }
    try:
        client = _redis()
        _prune(client, cutoff)
        pipe = client.pipeline(transaction=True)
        pipe.set(_event_key(event_id), json.dumps(row, separators=(",", ":")), ex=TTL_SECONDS)
        all_events = f"{PREFIX}:events:all" if platform == "web" else f"{PREFIX}:events:android:all"
        pipe.zadd(all_events, {event_id: score})
        event_index = _event_index(action, platform)
        pipe.zadd(event_index, {event_id: score})
        pipe.expire(all_events, TTL_SECONDS)
        pipe.expire(event_index, TTL_SECONDS)
        for group in group_keys:
            people = _people_index(group, platform)
            pipe.zadd(people, {identity: score})
            pipe.expire(people, TTL_SECONDS)
        if account is None:
            visitor_index = _visitor_index(visitor_hash)
            pipe.zremrangebyscore(visitor_index, "-inf", cutoff)
            pipe.zadd(visitor_index, {event_id: score})
            pipe.expire(visitor_index, TTL_SECONDS)
        pipe.execute()
    except Exception:
        if request is not None and hasattr(request, "_motion_activity_cookie"):
            delattr(request, "_motion_activity_cookie")
        logger.warning("web_activity_redis_write_failed", exc_info=True)
        return None
    return row


def attach_cookie(response, request):
    token = getattr(request, "_motion_activity_cookie", None)
    if token:
        response.set_cookie(COOKIE, token, max_age=TTL_SECONDS, httponly=True,
                            secure=not settings.TESTING, samesite="Lax", path="/")
    return response


def link_guest_history(request, account):
    """Attach this browser's recent anonymous actions to its verified Google account."""
    token = request.COOKIES.get(COOKIE, "")
    if len(token) != 32 or any(ch not in "0123456789abcdef" for ch in token):
        return
    visitor_hash = _visitor_hash(token)
    try:
        client = _redis()
        now = timezone.now().timestamp()
        cutoff = now - TTL_SECONDS
        visitor_index = _visitor_index(visitor_hash)
        event_ids = [_text(value) for value in client.zrangebyscore(visitor_index, cutoff, "+inf")]
        newest_by_group = {}
        for event_id in event_ids:
            key = _event_key(event_id)
            raw = client.get(key)
            if not raw:
                continue
            row = json.loads(_text(raw))
            if row.get("account_id"):
                continue
            row["account_id"] = str(account.pk)
            row["email"] = account.email
            ttl = client.ttl(key)
            if ttl <= 0:
                continue
            platform = row.get("platform", "web")
            score = client.zscore(_event_index(row["action"], platform), event_id)
            if score is None:
                continue
            identity = f"u:{account.pk}"
            row["identity"] = identity
            client.set(key, json.dumps(row, separators=(",", ":")), ex=ttl)
            for group, (_, actions) in GROUPS.items():
                if row["action"] in actions:
                    newest_by_group[(group, platform)] = max(score, newest_by_group.get((group, platform), 0))
        pipe = client.pipeline(transaction=True)
        for (group, platform), score in newest_by_group.items():
            people = _people_index(group, platform)
            pipe.zrem(people, f"g:{visitor_hash}")
            pipe.zadd(people, {f"u:{account.pk}": score})
            pipe.expire(people, TTL_SECONDS)
        pipe.execute()
    except Exception:
        logger.warning("web_activity_redis_link_failed", exc_info=True)


def _union_count(client, keys, cutoff, suffix):
    if len(keys) == 1:
        return client.zcount(keys[0], cutoff, "+inf")
    temporary = f"{PREFIX}:query:{suffix}:{uuid.uuid4().hex}"
    client.zunionstore(temporary, keys, aggregate="MAX")
    count = client.zcount(temporary, cutoff, "+inf")
    client.delete(temporary)
    return count


def dashboard(step="", page_number=1, page_size=100, platform="all"):
    """Return five-day unique-user/action cards and one bounded detail page."""
    client = _redis()
    now = timezone.now()
    cutoff = now.timestamp() - TTL_SECONDS
    _prune(client, cutoff, force=True)
    platform = platform if platform in ("all", "web", "android") else "all"
    cards = []
    for key, (label, actions) in GROUPS.items():
        web_people = client.zcard(_people_index(key, "web"))
        android_people = client.zcard(_people_index(key, "android"))
        web_visits = sum(client.zcount(_event_index(action, "web"), cutoff, "+inf") for action in actions)
        android_visits = sum(client.zcount(_event_index(action, "android"), cutoff, "+inf") for action in actions)
        if platform == "web":
            people, visits = web_people, web_visits
        elif platform == "android":
            people, visits = android_people, android_visits
        else:
            people = _union_count(client, [_people_index(key, "web"), _people_index(key, "android")], cutoff, "people")
            visits = web_visits + android_visits
        cards.append({"key": key, "label": label, "count": people, "visits": visits,
                      "web_users": web_people, "web_visits": web_visits,
                      "android_users": android_people, "android_visits": android_visits})

    selected = GROUPS.get(step)
    title = selected[0] if selected else "All tracked activity"
    platforms = (platform,) if platform != "all" else ("web", "android")
    indexes = [_event_index(action, source) for action in selected[1] for source in platforms] if selected else [f"{PREFIX}:events:all" if source == "web" else f"{PREFIX}:events:android:all" for source in platforms]
    combined_key = f"{PREFIX}:query:{uuid.uuid4().hex}"
    if len(indexes) > 1:
        client.zunionstore(combined_key, indexes, aggregate="MAX")
        client.expire(combined_key, 60)
    else:
        combined_key = indexes[0]
    total = client.zcount(combined_key, cutoff, "+inf")
    try:
        page_number = max(1, int(page_number))
    except (TypeError, ValueError):
        page_number = 1
    num_pages = max(1, math.ceil(total / page_size))
    page_number = min(page_number, num_pages)
    start = (page_number - 1) * page_size
    ids = [_text(value) for value in client.zrevrangebyscore(
        combined_key, "+inf", cutoff, start=start, num=page_size
    )]
    if len(indexes) > 1:
        client.delete(combined_key)
    rows = []
    payloads = client.mget([_event_key(event_id) for event_id in ids]) if ids else []
    for event_id, raw in zip(ids, payloads):
        if not raw:
            continue
        try:
            event = json.loads(_text(raw))
            account_id = event.get("account_id", "")
            visitor_hash = event.get("visitor_hash", "")
            rows.append({
                "created_at": datetime.fromisoformat(event["created_at"]),
                "platform": event.get("platform", "web").title(),
                "action": ACTION_LABELS.get(event.get("action"), "Activity"),
                "page": event.get("page", ""),
                "pack": event.get("pack_id", ""),
                "user_id": account_id or "Guest",
                "email": event.get("email") or "—",
                "flow": ("user:" + account_id) if account_id else ("guest:" + visitor_hash[:10]),
            })
        except (KeyError, TypeError, ValueError):
            continue
    page = SimpleNamespace(
        number=page_number,
        paginator=SimpleNamespace(num_pages=num_pages),
        has_previous=page_number > 1,
        has_next=page_number < num_pages,
        previous_page_number=page_number - 1,
        next_page_number=page_number + 1,
    )
    return {"cards": cards, "events": rows, "page": page, "step": step if selected else "", "title": title, "platform": platform}
