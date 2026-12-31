"""Video Studio offers, separate from the live v1 credit-pack catalogue."""

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Job, Ledger, Subscription


PLANS = {
    "starter": ("Starter", 59900, 1000, 30, 15),
    "creator": ("Creator", 149900, 2500, 45, 45),
    "pro": ("Pro", 199900, 3500, 160, 60),
    "studio": ("Studio", 359900, 6500, 190, 120),
    "max": ("Max", 549900, 10000, 300, 180),
}

# A duration allowance is consumed by output seconds, rather than by requests.
FREE_ALLOWANCES = {"template_videos": 6, "images": 15, "motion_seconds": 15, "avatar_videos": 1}
FREE_AVATAR_SECONDS = 5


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
