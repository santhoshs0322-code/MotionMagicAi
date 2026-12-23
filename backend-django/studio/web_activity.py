"""Five-day activity, stored once per user with an event list on that record."""
import hashlib
import hmac
import json
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone
from django_redis import get_redis_connection

from . import authentication
from .models import Account, WebSession
from .search_indexing import FEATURE_PATHS

logger = logging.getLogger(__name__)
COOKIE = "motion_activity"
TTL_DAYS = 5
TTL_SECONDS = TTL_DAYS * 24 * 60 * 60
MAX_EVENTS_PER_USER = 500
ALLOWED_CLIENT_ACTIONS = {"mini_pack_open", "mini_pack_select", "pricing_pack_select"}
LANDING_PAGES = {"discover": "/discover/", **FEATURE_PATHS}
LANDING_CLICK_ACTIONS = {
    "landing_studio": "Studio clicks",
    "landing_android": "Google Play clicks",
    "landing_navigation": "Navigation clicks",
    "landing_demo_play": "Demo plays",
    "landing_demo_end": "Demo completions",
}
LANDING_ACTIONS = {"landing_view": "Page views", **LANDING_CLICK_ACTIONS}
LANDING_TIME_ZONE = ZoneInfo("Asia/Kolkata")
ACTION_LABELS = {
    "home_view": "Home page visit", "pricing_view": "Pricing page visit",
    "mini_pack_open": "Mini pack opened", "mini_pack_select": "Mini pack selected",
    "pricing_pack_select": "Pricing pack selected", "checkout_attempt": "Payment attempted",
    "payment_succeeded": "Payment succeeded", "feedback_submitted": "Feedback submitted",
    **LANDING_ACTIONS,
}
GROUPS = {
    "home": ("Home page visits", ("home_view",)),
    "pricing": ("Pricing page visits", ("pricing_view",)),
    "mini": ("Mini pack activity", ("mini_pack_open", "mini_pack_select")),
    "checkout": ("Payment attempts", ("pricing_pack_select", "checkout_attempt")),
    "paid": ("Successful payments", ("payment_succeeded",)),
    "feedback": ("Feedback submitted", ("feedback_submitted",)),
    "landing": ("Landing page activity", tuple(LANDING_ACTIONS)),
}
LEGACY_PREFIX = "motion:web-activity:v1"
PREFIX = "motion:user-activity:v1"
EXCLUDED_EMAILS = {"santhoshsam724@gmail.com", "balaji.tk@wipro.com"}

# Atomically prune the record's event list, append one action, and update only
# per-user sorted-set indexes. No Redis key is created per activity event.
_APPEND_EVENT = r"""
local raw = redis.call('GET', KEYS[1])
local row = {}
if raw then row = cjson.decode(raw) end
local now = tonumber(ARGV[2])
local cutoff = now - tonumber(ARGV[3])
local incoming = cjson.decode(ARGV[1])
local events = row.events or {}
local retained = {}
local duplicate = false
for i = 1, #events do
  local event = events[i]
  if tonumber(event.ts or 0) >= cutoff then
    if event.id == incoming.id then duplicate = true end
    table.insert(retained, event)
  end
end
if not duplicate then table.insert(retained, incoming) end
while #retained > tonumber(ARGV[4]) do table.remove(retained, 1) end
row.identity = ARGV[5]
row.account_id = ARGV[6]
row.email = ARGV[7]
row.visitor_hash = ARGV[8]
row.events = retained
row.last_seen = math.max(tonumber(row.last_seen or 0), now)
redis.call('SET', KEYS[1], cjson.encode(row), 'EX', tonumber(ARGV[3]))

local groups = {home=false, pricing=false, mini=false, checkout=false, paid=false, feedback=false, landing=false}
local platforms = {web=false, android=false}
local actionGroup = {
  home_view='home', pricing_view='pricing', mini_pack_open='mini', mini_pack_select='mini',
  pricing_pack_select='checkout', checkout_attempt='checkout', payment_succeeded='paid',
  feedback_submitted='feedback', landing_view='landing', landing_studio='landing',
  landing_android='landing', landing_navigation='landing', landing_demo_play='landing',
  landing_demo_end='landing'
}
local latest = {}
for i = 1, #retained do
  local event = retained[i]
  local p = event.platform
  if p == 'web' or p == 'android' then
    platforms[p] = true
    local g = actionGroup[event.action]
    if g then groups[g] = true; latest[g] = math.max(latest[g] or 0, tonumber(event.ts or 0)) end
  end
end
local identity = ARGV[5]
for i = 2, 4 do
  local p = (i == 3 and 'web') or (i == 4 and 'android') or nil
  local enabled = i == 2 or (p and platforms[p])
  if enabled then redis.call('ZADD', KEYS[i], row.last_seen, identity) else redis.call('ZREM', KEYS[i], identity) end
  redis.call('EXPIRE', KEYS[i], tonumber(ARGV[3]))
end
local keyIndex = 5
for _, g in ipairs({'home','pricing','mini','checkout','paid','feedback','landing'}) do
  local any = groups[g]
  if any then redis.call('ZADD', KEYS[keyIndex], latest[g], identity) else redis.call('ZREM', KEYS[keyIndex], identity) end
  redis.call('EXPIRE', KEYS[keyIndex], tonumber(ARGV[3]))
  keyIndex = keyIndex + 1
  for _, p in ipairs({'web','android'}) do
    local found = false
    if any then
      for j = 1, #retained do
        local event = retained[j]
        local eg = actionGroup[event.action]
        if eg == g and event.platform == p then found = true; break end
      end
    end
    if found then redis.call('ZADD', KEYS[keyIndex], latest[g], identity) else redis.call('ZREM', KEYS[keyIndex], identity) end
    redis.call('EXPIRE', KEYS[keyIndex], tonumber(ARGV[3]))
    keyIndex = keyIndex + 1
  end
end
if not duplicate and ARGV[9] then
  local tally = KEYS[#KEYS]
  redis.call('HINCRBY', tally, incoming.page .. ':' .. incoming.action, 1)
  redis.call('EXPIREAT', tally, tonumber(ARGV[9]))
end
return duplicate and 0 or 1
"""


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


def _identity_key(identity):
    return f"{PREFIX}:user:{hashlib.sha256(identity.encode()).hexdigest()}"


def _all_index():
    return f"{PREFIX}:users:all"


def _platform_index(platform):
    return f"{PREFIX}:users:{platform}"


def _group_index(group, platform="all"):
    return f"{PREFIX}:users:group:{group}:{platform}"


def _index_keys():
    return [_all_index(), _platform_index("web"), _platform_index("android"), *(
        key for group in GROUPS for key in (_group_index(group), _group_index(group, "web"), _group_index(group, "android"))
    )]


def _remove_identity(client, identity):
    pipe = client.pipeline(transaction=True)
    for key in _index_keys():
        pipe.zrem(key, identity)
    pipe.execute()


def _landing_key(day):
    return f"{PREFIX}:landing:{day.isoformat()}"


def _append_event(client, identity, account_id, email, visitor_hash, event, tally=False):
    now = float(event.get("ts") or timezone.now().timestamp())
    keys = [_identity_key(identity), *_index_keys()]
    encoded = json.dumps(event, separators=(",", ":"))
    args = [encoded, now, TTL_SECONDS, MAX_EVENTS_PER_USER, identity,
            account_id or "", email or "", visitor_hash or ""]
    if tally:
        day = datetime.fromtimestamp(now, LANDING_TIME_ZONE).date()
        keys.append(_landing_key(day))
        expires = datetime.combine(day + timedelta(days=TTL_DAYS), datetime.min.time(), LANDING_TIME_ZONE)
        args.append(int(expires.timestamp()))
    return client.eval(_APPEND_EVENT, len(keys), *keys, *args)


def landing_totals(client, now):
    today = now.astimezone(LANDING_TIME_ZONE).date()
    pipe = client.pipeline(transaction=False)
    for offset in range(TTL_DAYS):
        pipe.hgetall(_landing_key(today - timedelta(days=offset)))
    totals = {(page, action): 0 for page in LANDING_PAGES for action in LANDING_ACTIONS}
    for daily in pipe.execute():
        for field, count in daily.items():
            key = tuple(_text(field).split(":", 1))
            if key in totals:
                totals[key] += int(count)
    return [
        {"path": path, "counts": [totals[page, action] for action in LANDING_ACTIONS]}
        for page, path in LANDING_PAGES.items()
    ]


def _prune(client, cutoff):
    if not client.set(f"{PREFIX}:prune-lock", "1", ex=900, nx=True):
        return
    pipe = client.pipeline(transaction=True)
    for key in _index_keys():
        pipe.zremrangebyscore(key, "-inf", cutoff)
    pipe.execute()


def record(request=None, action="", page="", pack_id="", account=None, platform="web", target=""):
    """Append an allowlisted event to one five-day record for this account/browser."""
    if action not in ACTION_LABELS or platform not in ("web", "android"):
        return None
    landing = action in LANDING_ACTIONS
    if landing and (platform != "web" or page not in LANDING_PAGES):
        return None
    request = getattr(request, "_request", request)
    if account is None and request is not None:
        account = _account_from_session(request)
    if account is not None and account.email.casefold() in EXCLUDED_EMAILS:
        return None
    token = request.COOKIES.get(COOKIE, "") if request is not None else ""
    if len(token) != 32 or any(ch not in "0123456789abcdef" for ch in token):
        token = uuid.uuid4().hex if request is not None and account is None else ""
        if token:
            request._motion_activity_cookie = token
    visitor_hash = _visitor_hash(token) if token else (_visitor_hash("account:" + str(account.pk)) if account else "")
    identity = f"u:{account.pk}" if account is not None else f"g:{visitor_hash}"
    now = timezone.now()
    event = {"id": uuid.uuid4().hex, "ts": now.timestamp(), "action": action,
             "platform": platform, "page": str(page)[:80], "pack": str(pack_id)[:64]}
    if target:
        event["target"] = target
    try:
        client = _redis()
        _prune(client, now.timestamp() - TTL_SECONDS)
        _append_event(client, identity, str(account.pk) if account else "",
                      account.email if account else "", visitor_hash, event, tally=landing)
    except Exception:
        if request is not None and hasattr(request, "_motion_activity_cookie"):
            delattr(request, "_motion_activity_cookie")
        logger.warning("web_activity_redis_write_failed", exc_info=True)
        return None
    return event


def attach_cookie(response, request):
    token = getattr(request, "_motion_activity_cookie", None)
    if token:
        response.set_cookie(COOKIE, token, max_age=TTL_SECONDS, httponly=True,
                            secure=not settings.TESTING, samesite="Lax", path="/")
    return response


def link_guest_history(request, account):
    """Merge this browser's anonymous events into the one authenticated user record."""
    token = request.COOKIES.get(COOKIE, "")
    if len(token) != 32 or any(ch not in "0123456789abcdef" for ch in token):
        return
    guest_hash = _visitor_hash(token)
    guest_identity = f"g:{guest_hash}"
    try:
        client = _redis()
        guest_key = _identity_key(guest_identity)
        raw = client.get(guest_key)
        if not raw:
            return
        if account.email.casefold() in EXCLUDED_EMAILS:
            client.delete(guest_key)
            _remove_identity(client, guest_identity)
            return
        row = json.loads(_text(raw))
        identity = f"u:{account.pk}"
        for event in row.get("events", []):
            event["id"] = "linked-" + event.get("id", uuid.uuid4().hex)
            _append_event(client, identity, str(account.pk), account.email, guest_hash, event)
        client.delete(guest_key)
        _remove_identity(client, guest_identity)
    except Exception:
        logger.warning("web_activity_redis_link_failed", exc_info=True)


def _migrate_legacy(client, cutoff):
    """One-time merge old per-event Redis rows into per-user activity records."""
    if client.get(f"{PREFIX}:legacy-merged"):
        return
    lock = f"{PREFIX}:legacy-merge-lock"
    if not client.set(lock, "1", ex=900, nx=True):
        return
    try:
        for source in ("web", "android"):
            source_index = f"{LEGACY_PREFIX}:events:all" if source == "web" else f"{LEGACY_PREFIX}:events:android:all"
            ids = client.zrangebyscore(source_index, cutoff, "+inf")
            for offset in range(0, len(ids), 200):
                batch = [_text(value) for value in ids[offset:offset + 200]]
                payloads = client.mget([f"{LEGACY_PREFIX}:event:{event_id}" for event_id in batch])
                for event_id, raw in zip(batch, payloads):
                    if not raw:
                        continue
                    try:
                        old = json.loads(_text(raw))
                        email = old.get("email") or ""
                        if email.casefold() in EXCLUDED_EMAILS:
                            continue
                        account_id = old.get("account_id", "")
                        visitor_hash = old.get("visitor_hash", "")
                        identity = f"u:{account_id}" if account_id else f"g:{visitor_hash}"
                        score = client.zscore(source_index, event_id) or 0
                        event = {"id": "legacy-" + event_id, "ts": float(score),
                                 "action": old.get("action", ""), "platform": old.get("platform", source),
                                 "page": old.get("page", ""), "pack": old.get("pack_id", "")}
                        if event["action"] in ACTION_LABELS:
                            _append_event(client, identity, account_id, email, visitor_hash, event)
                    except (TypeError, ValueError, KeyError):
                        continue
        client.set(f"{PREFIX}:legacy-merged", "1", ex=TTL_SECONDS)
    finally:
        client.delete(lock)


def _union(client, indexes, suffix):
    if len(indexes) == 1:
        return indexes[0], False
    key = f"{PREFIX}:query:{suffix}:{uuid.uuid4().hex}"
    client.zunionstore(key, indexes, aggregate="MAX")
    client.expire(key, 60)
    return key, True


def _count_users(client, indexes, ignored):
    key, temporary = _union(client, indexes, "count")
    if ignored:
        client.zrem(key, *ignored)
    count = client.zcard(key)
    if temporary:
        client.delete(key)
    return count


def dashboard(step="", page_number=1, page_size=100, platform="all"):
    """Build a bounded user list; each row contains that user's recent event history."""
    client = _redis()
    now = timezone.now()
    cutoff = now.timestamp() - TTL_SECONDS
    _migrate_legacy(client, cutoff)
    _prune(client, cutoff)
    platform = platform if platform in ("all", "web", "android") else "all"
    selected = step if step in GROUPS else ""
    ignored = [f"u:{pk}" for pk in Account.objects.filter(email__iexact="santhoshsam724@gmail.com").values_list("pk", flat=True)]
    cards = []
    for key, (label, _) in GROUPS.items():
        web_users = _count_users(client, [_group_index(key, "web")], ignored)
        android_users = _count_users(client, [_group_index(key, "android")], ignored)
        indexes = [_group_index(key, source) for source in ((platform,) if platform != "all" else ("all",))]
        users = _count_users(client, indexes, ignored)
        cards.append({"key": key, "label": label, "count": users,
                      "web_users": web_users, "android_users": android_users})

    if selected:
        indexes = [_group_index(selected, source) for source in ((platform,) if platform != "all" else ("all",))]
    else:
        indexes = [_platform_index(platform)] if platform != "all" else [_all_index()]
    index, temporary = _union(client, indexes, "users")
    if ignored:
        client.zrem(index, *ignored)
    total = client.zcard(index)
    try:
        page_number = max(1, int(page_number))
    except (TypeError, ValueError):
        page_number = 1
    num_pages = max(1, math.ceil(total / page_size))
    page_number = min(page_number, num_pages)
    identities = [_text(item) for item in client.zrevrange(index, (page_number - 1) * page_size, page_number * page_size - 1)]
    if temporary:
        client.delete(index)
    payloads = client.mget([_identity_key(identity) for identity in identities]) if identities else []
    rows = []
    for identity, raw in zip(identities, payloads):
        if not raw:
            continue
        try:
            user = json.loads(_text(raw))
            if user.get("email", "").casefold() in EXCLUDED_EMAILS:
                continue
            events = [e for e in user.get("events", []) if float(e.get("ts", 0)) >= cutoff
                      and (not selected or e.get("action") in GROUPS[selected][1])
                      and (platform == "all" or e.get("platform") == platform)]
            events.sort(key=lambda e: float(e.get("ts", 0)), reverse=True)
            if selected and not events:
                continue
            platforms = sorted({e.get("platform", "web").title() for e in events})
            rows.append({
                "last_seen": datetime.fromtimestamp(float(user.get("last_seen", 0)), dt_timezone.utc),
                "platforms": platforms,
                "events": [{"time": datetime.fromtimestamp(float(e.get("ts", 0)), dt_timezone.utc),
                            "action": ACTION_LABELS.get(e.get("action"), "Activity"),
                            "platform": e.get("platform", "web").title(), "page": e.get("page", ""),
                            "pack": e.get("pack", ""), "target": e.get("target", "")} for e in events],
                "user_id": user.get("account_id") or "Guest",
                "email": user.get("email") or "Guest browser",
                "event_count": len(events),
            })
        except (TypeError, ValueError, KeyError):
            continue
    page = SimpleNamespace(number=page_number, paginator=SimpleNamespace(num_pages=num_pages),
        has_previous=page_number > 1, has_next=page_number < num_pages,
        previous_page_number=page_number - 1, next_page_number=page_number + 1)
    return {"cards": cards, "users": rows, "page": page, "step": selected,
            "landing_columns": LANDING_ACTIONS.values(),
            "landing_rows": landing_totals(client, now) if platform != "android" else [],
            "title": GROUPS[selected][0] if selected else "All tracked activity", "platform": platform}
