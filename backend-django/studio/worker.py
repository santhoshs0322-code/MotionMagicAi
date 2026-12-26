import uuid
import logging
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from . import provider, storage, thumbnails
from .models import Account, Job
from .services import ACTIVE_STATES, finish_job, TERMINAL

log = logging.getLogger(__name__)

@transaction.atomic
def claim():
    now = timezone.now()
    job = Job.objects.select_for_update(skip_locked=True, of=("self",)).filter(
        state__in=ACTIVE_STATES, next_attempt_at__lte=now,
    ).filter(
        # Deleted accounts are inactive. Use the stable field present in both
        # account schemas; a newer worker may run beside the pre-lifecycle API.
        ~Q(state="queued") | Q(account_id__in=Account.objects.filter(is_active=True).values("pk"))
    ).filter(Q(lease_until__isnull=True) | Q(lease_until__lt=now)).order_by("next_attempt_at").first()
    if not job:
        return None
    was_queued = job.state == "queued"
    if was_queued:
        job.state = "submitting"
    job.lease_id = uuid.uuid4()
    job.lease_until = now + timedelta(seconds=settings.GENERATION_LEASE_SECONDS)
    job.attempts += 1
    job.save()
    return job.pk, job.lease_id, was_queued

def run_one():
    from . import story_slots
    reaped = story_slots.reap_one()
    claimed = claim()
    if claimed is None:
        return reaped or thumbnails.generate()
    job_id, lease, fresh = claimed
    job = Job.objects.select_related("quote").get(pk=job_id)
    try:
        result = provider.submit(job) if fresh else provider.reconcile(job)
        # Never blindly resubmit after a timeout/crash: a provider may already have billed.
        if result["state"] == "not_found":
            log.warning("generation_job_provider_status_unknown job_id=%s attempts=%s", job.pk, job.attempts)
            reschedule(job, lease, "uncertain", "provider_status_unknown")
            return True
        if result["state"] in TERMINAL:
            cost = result.get("cost_paise")
            if type(cost) is not int or not 0 <= cost <= job.quote.provider_cost_paise or result.get("currency") != "INR":
                raise ValueError("Invalid cost")
            asset = storage.provider_output(job, result.get("output", {})) if result["state"] == "succeeded" else None
            if asset is not None:
                thumbnails.generate(asset.pk)
            error = result.get("error_code")
            if not isinstance(error, str) or error not in {"invalid_reference", "content_policy_violation", "speech_too_long"}:
                error = "provider_failed"
            finish_job(job.pk, result["state"], cost, asset, error if result["state"] == "failed" else "", lease)
            if result["state"] == "failed":
                log.warning("generation_job_failed job_id=%s model=%s error_code=%s provider_id=%s", job.pk, job.quote.payload.get("model", "unknown"), error, job.provider_id or "none")
            if job.quote.payload.get("model") == "motion:long-story" or job.quote.payload.get("video_studio_export"):
                try:
                    # Only the worker that actually settled the job may remove its parts.
                    if Job.objects.filter(pk=job.pk, state__in=TERMINAL).exists():
                        if job.quote.payload.get("video_studio_export"):
                            from .video_studio_exports import cleanup
                        else:
                            from .long_story import cleanup
                        cleanup(job)
                except Exception:
                    log.exception("story_intermediate_cleanup_delayed job_id=%s", job.pk)
            log.info("generation_job_terminal job_id=%s state=%s attempts=%s", job.pk, result["state"], job.attempts)
        else:
            provider_id = result.get("id", "")
            if not isinstance(provider_id, str) or len(provider_id) > 200:
                raise ValueError("Invalid provider ID")
            Job.objects.filter(pk=job.pk, lease_id=lease).update(provider_id=provider_id)
            if fresh:
                log.info("generation_job_submitted job_id=%s provider=%s", job.pk, job.quote.rate.provider_model)
            reschedule(job, lease, "running", delay=result.get("poll_after_seconds", 15))
    except Exception:
        # Keep the hold until the provider gives a definitive result. Alert on old uncertain jobs.
        log.exception("generation_job_poll_failed job_id=%s state=%s attempts=%s", job.pk, job.state, job.attempts)
        reschedule(job, lease, "uncertain", "provider_status_unknown")
    return True

def reschedule(job, lease, state, error="", delay=None):
    # Provider generation duration is outside our control. Check known running
    # requests frequently; use exponential backoff only when status is unknown.
    delay = (delay if type(delay) is int and 1 <= delay <= 15 else 15) if state == "running" else min(900, 15 * 2 ** min(job.attempts, 6))
    Job.objects.filter(pk=job.pk, lease_id=lease).exclude(state__in=TERMINAL).update(state=state, error_code=error, lease_id=None, lease_until=None, next_attempt_at=timezone.now() + timedelta(seconds=delay))
