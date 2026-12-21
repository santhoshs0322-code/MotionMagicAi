"""Asynchronous export of already generated dialogue scenes to a private S3 MP4."""
import json
import logging
import re
import subprocess
import uuid

import boto3
import certifi
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

from . import storage

log = logging.getLogger(__name__)
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
UNRESOLVED = {"posting", "submitted"}


def client():
    # A failed create response can be ambiguous. Keep application-level checkpoints
    # and disable SDK retries so a worker never repeats a paid submission.
    return boto3.client("mediaconvert", region_name=settings.AWS_REGION,
        config=Config(connect_timeout=3, read_timeout=12, retries={"total_max_attempts": 1}),
        **storage.aws_credentials())


def scene_key(job, step):
    output = step["output"]
    scene_id = uuid.UUID(step["asset_job_id"])
    key = f"accounts/{job.account_id}/video/generated/{scene_id}/generated.mp4"
    if output["key"] != key or output["mime"] != "video/mp4" or not 0 < output["size"] <= settings.GEMINI_MAX_VIDEO_BYTES:
        raise ValueError("Invalid MediaConvert scene")
    return key


def probe_scene(key):
    url = storage.client().generate_presigned_url("get_object",
        Params={"Bucket": settings.S3_BUCKET, "Key": key}, ExpiresIn=60)
    try:
        # MOV probing reads track metadata via S3 ranges. It does not decode or
        # normalize the scene. Never log a subprocess exception with this URL.
        result = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "https,tls,tcp",
            "-tls_verify", "1", "-ca_file", certifi.where(),
            "-f", "mov", "-show_entries", "stream=codec_type,duration", "-of", "json", url],
            check=True, timeout=12, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        streams = json.loads(result.stdout)["streams"]
        video = next((row for row in streams if row["codec_type"] == "video"), {})
        return 14.95 <= float(video.get("duration", 0)) <= 15.05 and any(
            row["codec_type"] == "audio" and float(row.get("duration", 0)) > 0 for row in streams
        )
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError):
        return False


def job_settings(job, keys):
    width, height = SIZES[job.quote.payload["aspect_ratio"]]
    return {
        "TimecodeConfig": {"Source": "ZEROBASED"},
        "Inputs": [{
            "FileInput": f"s3://{settings.S3_BUCKET}/{key}",
            "TimecodeSource": "ZEROBASED",
            "AudioSelectors": {"Dialogue": {"SelectorType": "TRACK", "Tracks": [1]}},
        } for key in keys],
        "OutputGroups": [{
            "OutputGroupSettings": {
                "Type": "FILE_GROUP_SETTINGS",
                "FileGroupSettings": {
                    "Destination": f"s3://{settings.S3_BUCKET}/{storage.output_prefix(job)}generated",
                },
            },
            "Outputs": [{
                "ContainerSettings": {"Container": "MP4", "Mp4Settings": {"MoovPlacement": "PROGRESSIVE_DOWNLOAD"}},
                "VideoDescription": {
                    "Width": width, "Height": height, "ScalingBehavior": "DEFAULT",
                    "CodecSettings": {"Codec": "H_264", "H264Settings": {
                        "FramerateControl": "SPECIFIED", "FramerateNumerator": 24, "FramerateDenominator": 1,
                        "RateControlMode": "CBR", "Bitrate": 4_000_000, "QualityTuningLevel": "SINGLE_PASS",
                    }},
                },
                "AudioDescriptions": [{
                    "AudioSourceName": "Dialogue",
                    "CodecSettings": {"Codec": "AAC", "AacSettings": {
                        "Bitrate": 96_000, "CodingMode": "CODING_MODE_2_0", "SampleRate": 48_000,
                    }},
                }],
            }],
        }],
    }


def advance(job, ordered_scenes):
    from .long_story import outcome, save

    context = job.provider_context.setdefault("media_convert", {"state": "checking", "checked": 0})
    state = context["state"]
    running = {"state": "running", "id": job.provider_id}

    if state == "posting":
        # A crash or an ambiguous response means AWS might be using these inputs.
        # Leave them intact for operator reconciliation and never submit twice.
        return outcome(job)
    if state == "terminal":
        return outcome(job)
    if state == "complete":
        return outcome(job, storage.existing_generated_video(job))
    if state == "checking":
        keys = [scene_key(job, step) for step in ordered_scenes]
        if len(keys) != job.quote.payload["units"] // 15 or len(set(keys)) != len(keys):
            raise ValueError("Incomplete MediaConvert story")
        checked = context["checked"]
        if checked < len(keys):
            if probe_scene(keys[checked]):
                context["checked"] += 1
                save(job)
                return {**running, "poll_after_seconds": 1}
            context["state"] = "local"
            save(job)
            log.info("story_mediaconvert_input_requires_normalization job_id=%s", job.pk)
            return None

        aws = client()
        request = job_settings(job, keys)
        context["state"] = "posting"
        save(job)
        try:
            response = aws.create_job(
                Role=settings.MEDIACONVERT_ROLE_ARN, Settings=request,
                ClientRequestToken=f"motion-story-{job.pk}", UserMetadata={"motion_job_id": str(job.pk)},
            )
        except ClientError as error:
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
            log.warning("story_mediaconvert_submit_failed job_id=%s http_status=%s", job.pk, status)
            if 400 <= status < 500 and status not in (408, 409):
                context["state"] = "local"
                save(job)
                return None
            return outcome(job)
        except BotoCoreError as error:
            log.warning("story_mediaconvert_submit_unknown job_id=%s error_type=%s", job.pk, type(error).__name__)
            return outcome(job)
        identifier = response.get("Job", {}).get("Id", "")
        if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", identifier):
            return outcome(job)
        context.update(state="submitted", id=identifier)
        save(job)
        log.info("story_mediaconvert_submitted job_id=%s aws_job_id=%s", job.pk, identifier)
        return {**running, "id": identifier}

    try:
        remote = client().get_job(Id=context["id"])["Job"]
    except (BotoCoreError, ClientError) as error:
        raise RuntimeError(f"MediaConvert status temporarily unavailable ({type(error).__name__})") from None
    status = remote["Status"]
    if status in ("SUBMITTED", "PROGRESSING"):
        return {**running, "id": context["id"]}
    if status in ("ERROR", "CANCELED"):
        context["state"] = "terminal"
        save(job)
        log.warning("story_mediaconvert_failed job_id=%s aws_job_id=%s status=%s error_code=%s",
            job.pk, context["id"], status, remote.get("ErrorCode"))
        return outcome(job)
    if status != "COMPLETE":
        raise ValueError("Unexpected MediaConvert status")

    context["warning_codes"] = sorted({
        warning["Code"] for warning in remote.get("Warnings", []) if type(warning.get("Code")) is int
    })
    timing = remote.get("Timing", {})
    if timing.get("SubmitTime") and timing.get("FinishTime"):
        context["export_seconds"] = round((timing["FinishTime"] - timing["SubmitTime"]).total_seconds(), 2)
    durations = [item.get("DurationInMs") for group in remote.get("OutputGroupDetails", [])
        for item in group.get("OutputDetails", [])]
    output = storage.existing_generated_video(job)
    expected_ms = job.quote.payload["units"] * 1000
    if not output or len(durations) != 1 or type(durations[0]) is not int or abs(durations[0] - expected_ms) > 1500:
        context["state"] = "terminal"
        save(job)
        log.warning("story_mediaconvert_invalid_output job_id=%s aws_job_id=%s", job.pk, context["id"])
        return outcome(job)
    context["state"] = "complete"
    save(job)
    return outcome(job, output)
