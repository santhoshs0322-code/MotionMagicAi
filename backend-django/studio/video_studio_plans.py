"""Video Studio offers, separate from the live v1 credit-pack catalogue."""

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Job, Ledger, Subscription


PLANS = {
    "starter": ("Lite", 49900, 1000, 30, 15),
    "creator": ("Essential", 99900, 2500, 60, 30),
    "pro": ("Plus", 149900, 3500, 120, 60),
    "studio": ("Premium", 249900, 6500, 180, 100),
    "max": ("Ultimate", 399900, 10000, 300, 180),
}

# A duration allowance is consumed by output seconds, rather than by requests.
FREE_ALLOWANCES = {"template_videos": 6, "images": 15, "motion_seconds": 15, "avatar_videos": 1}
FREE_AVATAR_SECONDS = 5


def plan_name(tier):
    return "Free" if tier == "free" else PLANS[tier][0]


def estimated_output_counts(credits, image_story_seconds, motion_seconds):
    image_story_credits = (image_story_seconds * 200 + 29) // 30
    return {
        "template_videos": credits // 100,
        "images": credits // 10,
        "image_stories_at_max": credits // image_story_credits,
        "motion_videos_at_max": credits // (motion_seconds * 50),
        "avatar_videos_15_seconds": credits // 250,
    }


def plan_catalogue():
    return [
        {
            "id": slug, "name": name, "monthly_price_paise": price,
            "monthly_credits": credits,
            "image_story_max_seconds": image_seconds, "motion_max_seconds": motion_seconds,
            "estimated_outputs": estimated_output_counts(credits, image_seconds, motion_seconds),
        }
        for slug, (name, price, credits, image_seconds, motion_seconds) in PLANS.items()
    ]


@transaction.atomic
def credit_usage(account):
    """Show actual wallet credits and the verified grant for this billing period."""
    from .services import wallet_for_update

    wallet = wallet_for_update(account)
    current = None
    period = wallet.monthly_period_key
    if period and wallet.monthly_expires_at and wallet.monthly_expires_at > timezone.now():
        current = Subscription.objects.filter(
            account=account, last_grant_key=period, state__in=("active", "grace", "cancelled"),
            expires_at__gt=timezone.now(),
        ).first()
    result = {
        "plan": current.get_plan_display() if current else "Free",
        "status": current.get_state_display() if current else "",
        "expires_at": current.expires_at if current else None,
        "available": wallet.available_paise,
        "reserved": wallet.held_paise,
        "monthly": wallet.monthly_available_paise,
        "free": wallet.free_available_paise,
        "purchased": wallet.topup_available_paise,
    }
    if current:
        grant = Ledger.objects.filter(account=account, reference=period, kind="subscription").values_list(
            "balance_delta", flat=True).first()
        if grant is not None:
            # Reservations from a prior period may still be settling after renewal.
            held = Job.objects.filter(account=account, monthly_period_key=period, settled_at__isnull=True).aggregate(
                total=Sum("monthly_reserved_paise"))["total"] or 0
            result.update(monthly_granted=grant, monthly_reserved=held,
                          monthly_used=max(0, grant - held - result["monthly"]))
    return result


# Internal plan rollout. Never accept a tier, period or usage from the client.
FEATURES = {
    "template_videos": "Template videos", "images": "AI images",
    "motion_seconds": "GenAI video", "image_story_seconds": "Image stories",
    "avatar_videos": "Avatar videos", "songs": "Song videos",
    "photo_edits": "Photo edits", "voice_seconds": "Voiceovers", "long_stories": "Long stories",
}
LIMITS = {
    "free": (3, 5, 5, 15, 0, 0, 3, 15, 0),
    "starter": (10, 20, 15, 30, 1, 1, 15, 60, 0),
    "creator": (20, 40, 30, 60, 2, 2, 30, 180, 0),
    "pro": (35, 75, 60, 120, 3, 3, 50, 300, 1),
    "studio": (60, 125, 100, 180, 5, 5, 80, 600, 2),
    "max": (100, 200, 180, 300, 8, 8, 120, 900, 3),
}


def trial_limits(account):
    if assigned_plan(account) == "free":
        limits = dict(zip(FEATURES, LIMITS["free"]))
        return {key: limits[key] for key in FREE_ALLOWANCES}
    return FREE_ALLOWANCES.copy()


def monthly_budget_cents(tier, exchange):
    # Retain the conservative 10/12 pricing reserve even for monthly-only rollout.
    # INR paise / INR per USD yields USD cents. Floor to avoid overspending.
    if exchange <= 0:
        from .errors import Problem
        raise Problem("Plan pricing requires a configured USD to INR rate.", 503)
    return int(PLANS[tier][1] * 10 * 85 * 60 / (12 * 118 * 100 * exchange))


def check_budget(account, tier, month, cost):
    from django.conf import settings
    from .errors import Problem, PlanLimit
    if cost <= 0:
        raise Problem("This model needs a provider cost before it can be used.", 409)
    cap = monthly_budget_cents(tier, settings.USD_INR_RATE)
    rows = Job.objects.filter(account=account, quote__payload__plan_period=month).values_list(
        "actual_cost_paise", "quote__provider_cost_paise", "quote__overhead_paise", "state", "attempts")
    spent = sum((actual if actual is not None else estimate) + overhead
                for actual, estimate, overhead, state, attempts in rows
                if actual or attempts or state not in ("failed", "cancelled"))
    if spent + cost > cap:
        raise PlanLimit("This creation exceeds your monthly generation budget. Try a shorter creation or a lower-cost model.")


PRODUCTS = {f"motion_{slug}_monthly": slug for slug in PLANS}


def monthly_checkout(account):
    from django.conf import settings
    from .video_studio_access import preview_allowed
    return bool(settings.VIDEO_STUDIO_PLAY_MONTHLY and settings.PLAY_ENABLED
                and settings.USD_INR_RATE > 0 and not settings.VIDEO_STUDIO_TEST_PLAN
                and preview_allowed(account))


def current_subscription(account):
    if getattr(account, "legacy_flow", False):
        return None
    return Subscription.objects.filter(
        account=account, studio_monthly=True, replaced=False,
        state__in=("active", "grace", "cancelled"), expires_at__gt=timezone.now()
    ).order_by("-created_at").first()


def billing_period(account, tier):
    from zoneinfo import ZoneInfo
    from .authentication import digest
    from .errors import Problem
    sub = current_subscription(account)
    if sub:
        if tier != sub.plan:
            raise Problem("Your plan changed. Refresh and try again.", 409)
        return "play-" + digest(sub.latest_order_id), sub.expires_at.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
    if monthly_checkout(account) and tier != "free":
        raise Problem("Your subscription changed. Refresh your plan.", 409)
    return period()


def assigned_plan(account):
    from django.conf import settings
    from .video_studio_access import preview_allowed
    sub = current_subscription(account)
    if sub:
        return sub.plan
    if monthly_checkout(account):
        return "free"
    tier = settings.VIDEO_STUDIO_TEST_PLAN
    return tier if tier in LIMITS and preview_allowed(account) else ""


def period():
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    start = timezone.now().astimezone(ZoneInfo("Asia/Kolkata")).date().replace(day=1)
    return start.isoformat(), (start + timedelta(days=32)).replace(day=1).isoformat()


def monthly_usage(account, month):
    used = dict.fromkeys(FEATURES, 0)
    rows = Job.objects.filter(account=account, quote__payload__plan_period=month).exclude(
        state__in=("failed", "cancelled")).values_list("quote__payload__plan_feature", "quote__payload__plan_units")
    for feature, units in rows:
        used[feature] += units
    return used


def comparison(account, tier, remaining):
    month, reset = billing_period(account, tier)
    sub = current_subscription(account)
    if tier == "free":
        included = trial_limits(account)
        used = {k: included[k] - v for k, v in remaining.items()}
        used.update(monthly_usage(account, "one-time"))
    else:
        used = monthly_usage(account, month)
    return {
        "play_monthly": monthly_checkout(account),
        "play_product": sub.product_id if sub else "",
        "deferred_changes": True,
        "pending_product": (sub.pending_product_id or "") if sub else "",
        "renewing": bool(sub and sub.auto_renewing),
        "current": tier, "current_name": plan_name(tier), "reset": reset if tier != "free" else None,
        "features": [{"key": k, "label": label, "unit": "sec" if k.endswith("_seconds") else "",
                      "used": used.get(k, 0)} for k, label in FEATURES.items()],
        "tiers": [{"id": slug, "name": plan_name(slug), "price": PLANS[slug][1] // 100 if slug in PLANS else 0,
                   "product_id": f"motion_{slug}_monthly" if slug in PLANS else "",
                   "limits": dict(zip(FEATURES, limits))} for slug, limits in LIMITS.items()],
    }


def plan_charge(account, payload, charge, *, cost, submitting=False):
    from .errors import Problem, PlanLimit
    tier = assigned_plan(account)
    if submitting and payload.get("test_plan", "") != tier:
        raise Problem("Your plan changed. Review your creation again.", 409)
    if not tier:
        return charge
    if tier == "free" and payload.get("video_studio_trial"):
        payload["test_plan"] = tier
        return 0
    if payload.get("video_studio_trial"):
        raise Problem("Your monthly plan already covers this creation.", 409)
    feature = {"template": "template_videos", "avatar": "avatar_videos", "song": "songs"}.get(
        payload.get("video_studio_export"))
    units = 1
    if not feature:
        if payload["model"] == "motion:long-story":
            feature = "long_stories"
        elif payload["kind"] == "video":
            feature, units = "motion_seconds", payload["units"]
        elif payload["kind"] == "voice":
            # The provider quotes text before audio exists. Estimate 12 characters/sec.
            feature, units = "voice_seconds", max(1, (len(payload["prompt"]) + 11) // 12)
        elif payload["kind"] == "image":
            feature = "photo_edits" if payload["config"].get("photo_tool") else "images"
        else:
            raise Problem("This feature is not included in your plan.", 403)
    month, _ = billing_period(account, tier)
    if tier == "free":
        from django.conf import settings
        from .video_studio_generation import trial_eligible
        if not settings.VIDEO_STUDIO_TRIAL_ENABLED or not trial_eligible(account):
            raise PlanLimit("Free creation is unavailable for this account.")
        if feature not in ("voice_seconds", "photo_edits") or not 0 < cost <= 5:
            if feature in ("template_videos", "images", "motion_seconds"):
                from .video_studio_generation import remaining_trial
                if not remaining_trial(account)[feature]:
                    raise PlanLimit("You’ve used your free allowance for this feature.")
            raise PlanLimit("This option isn’t included in Free. Try a free option in Video Studio or compare plans.")
        month = "one-time"
    if submitting and payload.get("plan_period") != month:
        raise Problem("Your monthly limits reset. Review your creation again.", 409)
    limit = dict(zip(FEATURES, LIMITS[tier]))[feature]
    left = limit - monthly_usage(account, month)[feature]
    if units > left:
        suffix = " seconds" if feature.endswith("_seconds") else ""
        if not limit:
            raise PlanLimit(f"Your {plan_name(tier)} plan doesn’t include {FEATURES[feature].lower()}.")
        if left <= 0:
            raise PlanLimit(f"You’ve used your {FEATURES[feature].lower()} allowance.")
        raise PlanLimit(f"{FEATURES[feature]} · You need {units}{suffix} and have {left}{suffix} left.")
    if tier != "free":
        check_budget(account, tier, month, cost)
    if not submitting:
        payload.update(test_plan=tier, plan_feature=feature, plan_units=units, plan_period=month, plan_left=left-units)
    return 0


def usage_note(payload):
    if payload.get("test_plan") == "free":
        return "Uses your one-time free allowance"
    if not payload.get("plan_feature"):
        return ""
    feature = payload["plan_feature"]
    unit = " sec" if feature.endswith("_seconds") else ""
    return f"{FEATURES[feature]} · Uses {payload['plan_units']}{unit} · {payload['plan_left']}{unit} left after this creation"
