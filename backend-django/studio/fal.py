"""Durable asynchronous fal queue integration. Never retry a paid submission."""
import json
import logging
import re
import subprocess
from datetime import timedelta
from urllib.parse import urlsplit

import requests
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.utils import timezone

from . import fal_catalog, storage, reference_media
from .models import Job, Asset
from .errors import Problem

QUEUE = "https://queue.fal.run"
log = logging.getLogger(__name__)


def error_fields(data):
    """Return schema field/type names only, never provider messages or input values."""
    types, fields = set(), set()
    def collect(value, depth=0):
        if depth > 5:
            return
        if isinstance(value, dict):
            for key in ("type", "code"):
                name = value.get(key)
                if isinstance(name, str) and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,63}", name):
                    types.add(name)
            loc = value.get("loc")
            if isinstance(loc, list):
                field = ".".join(str(part) for part in loc[:6] if isinstance(part, (str, int)) and re.fullmatch(r"[a-zA-Z0-9_]{1,48}", str(part)))
                if field:
                    fields.add(field)
            for key in ("detail", "error", "errors"):
                collect(value.get(key), depth + 1)
        elif isinstance(value, list):
            for item in value[:20]:
                collect(item, depth + 1)
    collect(data)
    return ",".join(sorted(types)[:10]) or "none", ",".join(sorted(fields)[:10]) or "none"


def configured():
    return bool(settings.FAL_KEY and settings.S3_BUCKET)


def read_json(response, allow_errors=False):
    content = bytearray()
    for chunk in response.iter_content(64 * 1024):
        content.extend(chunk)
        if len(content) > 1024**2:
            raise ValueError("Provider response too large")
    data = json.loads(content)
    if not isinstance(data, dict) and not (allow_errors and isinstance(data, list)):
        raise ValueError("Invalid provider response")
    return data


def content_blocked(data, depth=0):
    """Use typed provider errors, never prompt text or human error-message matching."""
    if depth > 5:
        return False
    if isinstance(data, dict):
        if data.get("type") == "content_policy_violation" or data.get("code") == "content_policy_violation":
            return True
        return any(content_blocked(data.get(key), depth + 1) for key in ("detail", "error", "errors"))
    if isinstance(data, list):
        return any(content_blocked(item, depth + 1) for item in data[:100])
    return data == "content_policy_violation"


def blocked_result(job, rejected=False):
    return {**terminal(job, rejected=rejected), "error_code": "content_policy_violation"}


def rejected_result(job, response, rejected=False, stage="submit"):
    data = None
    try:
        data = read_json(response, allow_errors=True)
        if content_blocked(data):
            log.warning("fal_request_rejected job_id=%s stage=%s http_status=%s category=content_policy_violation", job.pk, stage, response.status_code)
            return blocked_result(job, rejected=rejected)
    except (ValueError, requests.RequestException):
        pass
    types, fields = error_fields(data)
    category = {400: "bad_request", 401: "authentication", 402: "provider_balance", 403: "permission", 404: "endpoint", 422: "validation", 429: "rate_limit"}.get(response.status_code, "provider_response")
    log.warning("fal_request_rejected job_id=%s model=%s stage=%s http_status=%s category=%s error_types=%s fields=%s", job.pk, job.quote.payload.get("model", "unknown"), stage, response.status_code, category, types, fields)
    return terminal(job, rejected=rejected)


def terminal(job, output=None, rejected=False):
    # This is the configured conservative cost allowance, NOT a fal invoice amount.
    # Failures release the customer's entire hold; ambiguous calls still consume budget.
    cost = job.provider_context.get("verified_cost", job.quote.provider_cost_paise)
    if type(cost) is not int or not 0 <= cost <= job.quote.provider_cost_paise:
        cost = job.quote.provider_cost_paise
    result = {"state": "succeeded" if output else "failed", "currency": "INR",
              "cost_paise": 0 if rejected else cost}
    if output:
        result["output"] = output
    return result


def submit(job):
    try:
        source_url = None
        reference_urls = []
        payload = job.quote.payload
        if payload.get("input_key"):
            asset = job.account.asset_set.get(pk=payload["asset_id"], key=payload["input_key"], ready=True, deleted=False)
            reference_video = bool(payload.get("config", {}).get("reference_video"))
            valid_media = (asset.mime == "video/mp4" and asset.size <= 200 * 1024**2) if reference_video else (
                asset.mime in {"image/png", "image/jpeg", "image/webp"} and asset.size <= settings.GEMINI_MAX_INPUT_BYTES)
            if not valid_media:
                return terminal(job, rejected=True)
            if reference_video:
                source_url, cost = reference_media.prepare_video(job, asset)
                job.provider_context = {**job.provider_context, "verified_cost": cost}
                if not Job.objects.filter(pk=job.pk, lease_id=job.lease_id).update(provider_context=job.provider_context):
                    raise ValueError("Worker lease was lost")
            else:
                storage.require_owner_key(asset)
                source_url = storage.client().generate_presigned_url("get_object", Params={"Bucket": settings.S3_BUCKET, "Key": asset.key}, ExpiresIn=86400)
        images = payload.get("reference_images", [])
        if len(images) != payload.get("reference_image_count", 0) or len(images) > payload["config"].get("max_reference_images", 0):
            raise ValueError("Invalid reference photos")
        for row in images:
            asset = job.account.asset_set.get(pk=row["id"], key=row["key"], ready=True, deleted=False)
            storage.require_owner_key(asset)
            if asset.mime not in {"image/png", "image/jpeg", "image/webp"} or not 0 < asset.size <= settings.GEMINI_MAX_INPUT_BYTES:
                raise ValueError("Invalid reference photo")
            reference_urls.append(storage.client().generate_presigned_url("get_object", Params={"Bucket": settings.S3_BUCKET, "Key": asset.key}, ExpiresIn=86400))
        endpoint, body = fal_catalog.request(payload, source_url, reference_urls)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, Problem, Asset.DoesNotExist) as error:
        log.warning("fal_input_prepare_failed job_id=%s exception=%s", job.pk, type(error).__name__)
        return {**terminal(job, rejected=True), "error_code": "invalid_reference"}
    except (BotoCoreError, ClientError) as error:
        code = error.response.get("Error", {}).get("Code", "unknown") if isinstance(error, ClientError) else "none"
        code = code if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", code) else "unknown"
        log.warning("fal_storage_prepare_failed job_id=%s exception=%s storage_code=%s", job.pk, type(error).__name__, code)
        # Nothing has been submitted to fal. A storage outage must not leave a hold.
        return terminal(job, rejected=True)
    try:
        with requests.post(f"{QUEUE}/{endpoint}", json=body, headers={"Authorization": f"Key {settings.FAL_KEY}"},
                           timeout=(5, 30), allow_redirects=False, stream=True) as response:
            if response.status_code not in (200, 201, 202):
                return rejected_result(job, response, rejected=response.status_code in (400, 401, 403, 404, 422, 429))
            data = read_json(response)
        if content_blocked(data):
            return blocked_result(job)
        identifier = data.get("request_id", "")
        if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", identifier):
            log.warning("fal_submit_invalid_response job_id=%s endpoint=%s reason=missing_or_invalid_request_id", job.pk, endpoint)
            return terminal(job)
        # Save before any result fetch. Reconciliation uses this ID after a worker restart.
        root = "/".join(endpoint.split("/")[:2])
        saved = Job.objects.filter(pk=job.pk, lease_id=job.lease_id).update(provider_id=identifier, provider_context={**job.provider_context, "root": root, "endpoint": endpoint})
        if not saved:
            raise ValueError("Worker lease was lost")
        return {"state": "running", "id": identifier}
    except requests.RequestException as error:
        log.warning("fal_submit_transport_failed job_id=%s endpoint=%s exception=%s", job.pk, endpoint, type(error).__name__)
        return terminal(job)


def media_url(value):
    url = urlsplit(value)
    host = url.hostname or ""
    allowed = host == "fal.media" or host.endswith(".fal.media") or (host == "storage.googleapis.com" and url.path.startswith("/falserverless/"))
    if url.scheme != "https" or not allowed or url.username or url.password or url.port not in (None, 443):
        raise ValueError("Untrusted provider media URL")
    return value


def download(job, data):
    if any(data.get("has_nsfw_concepts", [])):
        return blocked_result(job)
    video = job.quote.payload["kind"] == "video"
    output = data.get("video") if video else (data.get("images") or [data.get("image")])[0]
    if not isinstance(output, dict):
        return terminal(job)
    url = media_url(output["url"])
    # Credentials must NEVER be sent to the media host. Redirects are deliberately refused.
    with requests.get(url, stream=True, timeout=(5, 60), allow_redirects=False) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Unexpected media redirect")
        mime = response.headers.get("Content-Type", "").split(";")[0].lower()
        if mime == "application/octet-stream":
            mime = output.get("content_type", "video/mp4" if video else "")
        if mime not in ({"video/mp4"} if video else {"image/png", "image/jpeg", "image/webp"}):
            raise ValueError("Unsupported provider media")
        size = response.headers.get("Content-Length")
        limit = settings.GEMINI_MAX_VIDEO_BYTES if video else settings.GEMINI_MAX_OUTPUT_BYTES
        stored = storage.put_generated_stream(job, response.raw, mime, limit, int(size) if size else None)
    return terminal(job, stored)


def reconcile(job):
    video = job.quote.payload["kind"] == "video"
    existing = storage.existing_generated_video(job) if video else storage.existing_generated_image(job)
    if existing:
        return terminal(job, existing)
    # A crash between POST and saving its ID is ambiguous: refund, never duplicate it.
    if not job.provider_id or job.created_at < timezone.now() - timedelta(hours=24):
        return terminal(job)
    root = job.provider_context.get("root")
    allowed = {"fal-ai/kling-video", "fal-ai/pixverse", "fal-ai/qwen-image", "fal-ai/qwen-image-edit", "fal-ai/nano-banana", "fal-ai/bytedance", "openai/gpt-image-2.5", "openai/gpt-image-2", "bytedance/seedream", "fal-ai/z-image", "fal-ai/seedvr", "fal-ai/codeformer", "fal-ai/imageutils", "fal-ai/image-apps-v2"}
    if root not in allowed or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", job.provider_id):
        return terminal(job)
    base = f"{QUEUE}/{root}/requests/{job.provider_id}"
    headers = {"Authorization": f"Key {settings.FAL_KEY}"}
    with requests.get(base + "/status", headers=headers, timeout=(5, 30), stream=True, allow_redirects=False) as response:
        if response.status_code in (400, 422):
            return rejected_result(job, response, stage="status")
        response.raise_for_status()
        state = read_json(response).get("status")
    if state in ("IN_QUEUE", "IN_PROGRESS"):
        return {"state": "running", "id": job.provider_id}
    if state != "COMPLETED":
        raise ValueError("Unknown provider queue status")
    with requests.get(base, headers=headers, timeout=(5, 30), stream=True, allow_redirects=False) as response:
        if response.status_code in (400, 422):
            return rejected_result(job, response, stage="result")
        response.raise_for_status()
        result = read_json(response)
    if content_blocked(result):
        return blocked_result(job)
    if result.get("error") or result.get("detail"):
        return terminal(job)
    return download(job, result)
