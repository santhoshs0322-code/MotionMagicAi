"""Account-scoped trial reservations for existing image and short-video workers."""

from django.conf import settings
from django.utils import timezone

from . import services
from .errors import Problem
from .models import Job, Subscription
from .video_studio_access import preview_allowed
from .video_studio_plans import trial_limits, assigned_plan


# These rates are selected on the server and never disclosed by the v2 API.
# Cost allowances are in the wallet service's provider USD-cent units.
TRIAL_RATES = {
    "images": ("z-image-turbo-1k", 1, 1),
    "motion_seconds": ("pixverse-v6-360p-silent", 15, 3),
}
EXPORT_TRIALS = {"template_videos": ("template", 10), "avatar_videos": ("avatar", 35)}


def remaining_trial(account):
    jobs = Job.objects.filter(account=account, quote__payload__video_studio_trial__isnull=False)
    rows = jobs.exclude(state="cancelled", attempts=0).values_list(
        "quote__payload__video_studio_trial", "quote__payload__units",
    )
    remaining = trial_limits(account)
    for kind, units in rows:
        if kind in remaining and type(units) is int and units > 0:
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
    maximum = 1 if kind in EXPORT_TRIALS else TRIAL_RATES.get(kind, (None, 0, 0))[1]
    if type(units) is not int or not 1 <= units <= maximum:
        raise Problem("Choose a supported creation and duration.")
    if kind in EXPORT_TRIALS and not trial_options().get(kind):
        raise Problem("This free option is unavailable.", 409)
    if units > remaining_trial(account)[kind]:
        if assigned_plan(account) == "free":
            from .errors import PlanLimit
            raise PlanLimit("You’ve used your free allowance for this feature.")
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
    from .video_studio_exports import export_cost
    for kind, (export, limit) in EXPORT_TRIALS.items():
        if 0 < export_cost(export) <= limit:
            options[kind] = [1]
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
