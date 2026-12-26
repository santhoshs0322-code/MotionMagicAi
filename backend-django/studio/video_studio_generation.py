"""Account-scoped trial reservations for existing image and short-video workers."""

from django.conf import settings
from django.utils import timezone

from . import services
from .errors import Problem
from .models import Job, Subscription
from .video_studio_access import preview_allowed
from .video_studio_plans import FREE_ALLOWANCES


# These rates are selected on the server and never disclosed by the v2 API.
# Cost allowances are in the wallet service's provider USD-cent units.
TRIAL_RATES = {
    "images": ("z-image-turbo-1k", 1, 1),
    "motion_seconds": ("pixverse-v6-360p-silent", 15, 3),
}


def remaining_trial(account):
    jobs = Job.objects.filter(account=account, quote__payload__video_studio_trial__isnull=False)
    rows = jobs.exclude(state="cancelled", attempts=0).values_list(
        "quote__payload__video_studio_trial", "quote__payload__units",
    )
    remaining = FREE_ALLOWANCES.copy()
    for kind, units in rows:
            remaining[kind] = max(0, remaining[kind] - units)
    return remaining


def trial_eligible(account):
    return not Subscription.objects.filter(
        account=account, state__in=("active", "grace", "cancelled"),
        expires_at__gt=timezone.now(),
    ).exists()


def check_trial(account, kind, units):
    if not (preview_allowed(account) and settings.VIDEO_STUDIO_TRIAL_ENABLED):
        raise Problem("Free Video Studio generation is unavailable.", 409)
    if not trial_eligible(account):
        raise Problem("This one-time offer is for accounts without an active subscription.", 403)
    if kind not in TRIAL_RATES or type(units) is not int or not 1 <= units <= TRIAL_RATES[kind][1]:
        raise Problem("Choose a supported creation and duration.")
    if units > remaining_trial(account)[kind]:
        raise Problem("This free allowance has been used. Compare plans to continue.", 402)


def trial_options():
    if not settings.VIDEO_STUDIO_TRIAL_ENABLED:
        return {}
    rates = services.enabled_rates().in_bulk([rate for rate, _, _ in TRIAL_RATES.values()])
    options = {}
    for kind, (slug, maximum, cost_limit) in TRIAL_RATES.items():
        rate = rates.get(slug)
        if rate is None or not isinstance(rate.config, dict) or rate.unit_cost_paise + rate.overhead_paise > cost_limit:
            continue
        durations = rate.config.get("durations", []) if kind == "motion_seconds" else [1]
        if not isinstance(durations, list):
            continue
        units = sorted({value for value in durations if type(value) is int and 1 <= value <= min(maximum, rate.max_units)})
        if units:
            options[kind] = units
    return options


def create_trial_quote(account, kind, data):
    if not isinstance(kind, str) or kind not in TRIAL_RATES:
        raise Problem("Choose AI Image or GenAI Video.")
    if kind == "images" and "duration_seconds" in data:
        raise Problem("An image does not have a duration.")
    units = data.get("duration_seconds") if kind == "motion_seconds" else 1
    check_trial(account, kind, units)
    if units not in trial_options().get(kind, []):
        raise Problem("This free option is temporarily unavailable.", 409)
    rate_slug, _, cost_limit = TRIAL_RATES[kind]
    request = {"service": rate_slug, "prompt": data.get("prompt"), "input_kind": "text"}
    if "aspect_ratio" in data:
        request["aspect_ratio"] = data["aspect_ratio"]
    if kind == "motion_seconds":
        request.update(duration=units, generated_audio=False)
    return services.create_quote(account, request, studio_trial=(kind, cost_limit * units))
