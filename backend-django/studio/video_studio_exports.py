"""Private export quotes and durable jobs for template, avatar and song videos."""

import base64
import json
import logging
import re
import shutil
import subprocess
import tempfile
import textwrap
import wave
from datetime import timedelta
from pathlib import Path

import requests
from django.conf import settings
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .video_studio_language import speech_request
from . import fal, fal_catalog, services, storage, video_studio_voices, video_studio_render
from .errors import Problem
from .models import Job, Quote, Rate

log = logging.getLogger(__name__)
ENDPOINTS = {
    "avatar": "minimax/h3-max/lip-sync/image-to-video",
    "song": "fal-ai/ace-step",
}
DURATIONS = {"avatar": 5, "song": 15}
TITLES = {"template": "AI Video", "avatar": "Avatar Video", "song": "AI Song + Video"}
GENAI_STYLES = {"cartoon": "Animated cartoon", "realistic": "Cinematic photorealism", "vector": "Flat 2D vector animation"}
MAX_AUDIO = 8 * 1024**2
SIZE = (540, 960)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


class SpeechTooLong(ValueError):
    pass


def export_cost(kind):
    if (not settings.VIDEO_STUDIO_EXPORTS_ENABLED or not settings.S3_BUCKET
            or settings.DAILY_PROVIDER_BUDGET_PAISE <= 0 or settings.GENERATION_LEASE_SECONDS < 300):
        return 0
    if kind in ENDPOINTS and not settings.FAL_KEY:
        return 0
    if kind != "song" and not settings.ELEVENLABS_API_KEY:
        return 0
    return {
        "template": settings.VIDEO_STUDIO_TEMPLATE_COST,
        "avatar": settings.VIDEO_STUDIO_AVATAR_COST,
        "song": settings.VIDEO_STUDIO_SONG_COST,
    }.get(kind, 0)


def genai_options(account):
    results = {}
    preferences = {"motion": ("pixverse-v6-", "kling-3-omni-"), "image": ("z-image-turbo-", "qwen-image-", "gpt-image-2-")}
    rates = list(services.enabled_rates().filter(kind__in=("image", "video")).order_by("unit_cost_paise", "slug"))
    for mode, prefixes in preferences.items():
        for rate in rates:
            if not rate.slug.startswith(prefixes) or rate.kind != ("video" if mode == "motion" else "image"):
                continue
            config = rate.config
            if "text" not in config.get("input_modes", ()) or (mode == "motion" and config.get("generated_audio") is not False):
                continue
            durations = sorted({d for d in config.get("durations", []) if type(d) is int and 1 <= d <= min(15, rate.max_units)})
            if mode == "motion" and not durations:
                continue
            try:
                services.require_rate_access(account, rate)
            except Problem:
                continue
            results[mode] = (rate, durations)
            break
    return results


def create_genai_quote(account, data):
    mode, style, prompt = data.get("mode"), data.get("style"), data.get("prompt")
    if mode not in ("image", "motion") or not isinstance(style, str) or style not in GENAI_STYLES:
        raise Problem("Choose an output type and style.")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 500:
        raise Problem("Enter a prompt up to 500 characters.")
    focus = data.get("focus", "")
    if not isinstance(focus, str) or len(focus) > 120:
        raise Problem("Keep the visual direction under 120 characters.")
    result = genai_options(account).get(mode)
    if not result:
        raise Problem("This generation option is unavailable.", 409)
    rate, durations = result
    payload = {"service": rate.pk, "prompt": f"{GENAI_STYLES[style]}. {prompt.strip()}", "input_kind": "text"}
    if focus.strip():
        payload["prompt"] += f" Visual focus: {focus.strip()}"
    if mode == "motion":
        duration = data.get("duration_seconds")
        if type(duration) is not int or duration not in durations:
            raise Problem("Choose a supported duration.")
        payload.update(duration=duration, generated_audio=False)
    return services.create_quote(account, payload, studio_generation=True)


def create_quote(account, kind, data, storyboard=None):
    from .video_studio_generation import check_trial, trial_options

    cost = export_cost(kind)
    if not cost:
        raise Problem("This studio service is temporarily unavailable.", 409)
    prompt = data.get("prompt", "")
    maximum = {"template": 330, "avatar": 100, "song": 300}[kind]
    if not isinstance(prompt, str) or "\x00" in prompt or len(prompt.strip()) > maximum:
        raise Problem(f"Enter up to {maximum} characters.")
    if not prompt.strip() and not storyboard:
        raise Problem("Enter what you want to create.")
    payload = {
        "kind": "video", "model": f"motion:studio-{kind}", "video_studio_export": kind,
        "prompt": prompt.strip(), "units": DURATIONS.get(kind, 1), "revision": 1, "config": {},
        "storage_layout": "media-v1",
    }
    if kind == "song":
        payload["aspect_ratio"] = "9:16"
    if kind in DURATIONS:
        payload["duration"] = DURATIONS[kind]
    if kind in ("avatar", "template"):
        payload["language_code"] = data.get("language_code", "")
    if storyboard:
        ratio = data.get("aspect_ratio", "9:16")
        if not isinstance(ratio, str) or ratio not in video_studio_render.FORMATS:
            raise Problem("Choose portrait, landscape or square.")
        payload["aspect_ratio"] = ratio
        subtitles = data.get("subtitles", True)
        if type(subtitles) is not bool:
            raise Problem("Choose whether to show subtitles.")
        narration = " ".join(storyboard["answers"].values())
        if data.get("canvas") is True:
            from .video_studio_utils import VOICE_RATES
            if "voice_profile" in data:
                try:
                    payload["voice_profile"] = video_studio_voices.checked_profile(data["voice_profile"])
                except ValueError as exc:
                    raise Problem("Invalid narrator preferences.") from exc
            tone = data.get("voice_tone", "")
            if not isinstance(tone, str) or (tone and tone not in video_studio_voices.STABILITY):
                raise Problem("Choose a supported narration tone.")
            if tone:
                payload["voice_tone"] = tone
            payload["voice_rate"] = VOICE_RATES[data.get("voice_pace", "relaxed")]
        payload.update(music=storyboard["music"], scenes=storyboard["scenes"], duration=storyboard["duration_seconds"],
                       prompt=storyboard["prompt"], template_category=storyboard.get("template_category", ""),
                       stock_clips=storyboard.get("stock_clips", []), continuous_voiceover=True,
                       voice_context=" ".join((storyboard.get("template_category", ""), narration)),
                       subtitles=subtitles)
    elif data.get("photo_id") is not None and kind != "avatar":
        raise Problem("This creation does not use a photo.")
    if kind == "avatar" and (data.get("photo_id") is None or data.get("consent") is not True):
        raise Problem("Choose a photo you have permission to animate.")
    if data.get("photo_id") is not None:
        photo = services.source_asset(account, data["photo_id"], "video", {})
        payload.update(asset_id=str(photo.pk), input_key=photo.key, input_kind="image")
    if kind == "song":
        lyrics = data.get("lyrics", "")
        if not isinstance(lyrics, str) or "\x00" in lyrics or len(lyrics) > 600:
            raise Problem("Enter up to 600 characters of original lyrics.")
        payload["lyrics"] = lyrics.strip()
    trial = data.get("trial", False)
    if type(trial) is not bool:
        raise Problem("Invalid trial selection.")
    charge = services.price(cost)
    if trial:
        trial_kind = {"template": "template_videos", "avatar": "avatar_videos"}.get(kind)
        if not trial_kind or not trial_options().get(trial_kind):
            raise Problem("This free option is unavailable.", 409)
        check_trial(account, trial_kind, 1)
        payload["video_studio_trial"] = trial_kind
        charge = 0
    rate, _ = Rate.objects.get_or_create(
        slug=f"studio-export-{kind}", defaults={"title": TITLES[kind], "kind": "video",
        "provider_model": payload["model"], "unit_cost_paise": 0, "enabled": False},
    )
    from .video_studio_plans import plan_charge
    charge = plan_charge(account, payload, charge, cost=cost)
    return Quote.objects.create(
        account=account, rate=rate, payload=payload,
        payload_hash=services.digest(json.dumps(payload, sort_keys=True)),
        provider_cost_paise=cost, overhead_paise=0, markup_bps=settings.MARKUP_BPS,
        fee_bps=settings.STORE_FEE_BPS, charge_paise=charge,
        expires_at=timezone.now() + timedelta(minutes=5),
    )


def _save(job, stage, **values):
    context = {**job.provider_context, **values, "studio_stage": stage}
    if not Job.objects.filter(pk=job.pk, lease_id=job.lease_id).update(provider_context=context):
        raise RuntimeError("Video Studio lease expired.")
    job.provider_context = context


def _signed(key):
    return storage.client().generate_presigned_url(
        "get_object", Params={"Bucket": settings.S3_BUCKET, "Key": key}, ExpiresIn=3600,
    )


def _audio_key(job):
    return storage.output_prefix(job) + "narration.wav"


def cleanup(job):
    if job.quote.payload.get("video_studio_export") in ("template", "avatar"):
        client = storage.client()
        client.delete_object(Bucket=settings.S3_BUCKET, Key=_audio_key(job))
        if job.quote.payload.get("scene_voiceover"):
            count = min(job.provider_context.get("scenes_done", 0) + 1, len(job.quote.payload["scenes"]))
            for index in range(count):
                client.delete_object(Bucket=settings.S3_BUCKET, Key=_scene_audio_key(job, index))


def _scene_audio_key(job, index):
    return storage.output_prefix(job) + f"scene-{index}-voice.wav"


def _copy_object(key, file, limit):
    with storage.client().get_object(Bucket=settings.S3_BUCKET, Key=key)["Body"] as source, file.open("wb") as target:
        shutil.copyfileobj(storage.LimitedReader(source, limit), target)


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    *map(str, args)], check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _speech(job, text, duration, directory, voice_id, key=None, pause=0.15):
    original = directory / "voice.mp3"
    with requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
        json=speech_request(text, video_studio_voices.MODEL, job.quote.payload.get("language_code", "")), timeout=(5, 50),
        stream=True, allow_redirects=False,
    ) as response, original.open("wb") as target:
        if response.status_code != 200:
            raise ValueError("Speech request failed")
        shutil.copyfileobj(storage.LimitedReader(response.raw, MAX_AUDIO), target)
    raw = directory / "voice-raw.wav"
    _ffmpeg("-i", original, "-t", duration * 3, "-ar", 44100, "-ac", 1, raw)
    with wave.open(str(raw), "rb") as input_file:
        seconds = input_file.getnframes() / input_file.getframerate()
    speed = max(1, seconds / (duration - pause - .12))
    if speed > 2:
        raise SpeechTooLong
    output = directory / "voice.wav"
    delay = ",adelay=100" if key else ""
    _ffmpeg("-i", raw, "-af", f"atempo={speed:.5f}{delay},apad", "-t", duration, output)
    storage.client().upload_file(str(output), settings.S3_BUCKET, key or _audio_key(job), ExtraArgs={"ContentType": "audio/wav"})
    return output


def _upload_video(job, path):
    with path.open("rb") as source:
        return storage.put_generated_stream(
            job, source, "video/mp4", settings.GEMINI_MAX_VIDEO_BYTES, path.stat().st_size,
        )


def _slide(path, index, title, caption, photo=None):
    palette = ("#23184d", "#153850", "#3b1b45", "#183c3e", "#452542")
    canvas = Image.new("RGB", SIZE, palette[index % len(palette)])
    draw = ImageDraw.Draw(canvas)
    for offset in range(5):
        radius = 170 + offset * 32
        x = 80 + ((index * 122) % 400)
        draw.ellipse((x-radius, 325-radius, x+radius, 325+radius), outline="#a887cb", width=2)
    if photo is not None:
        canvas.paste(ImageOps.contain(photo, (452, 500)), (44, 54))
    draw.rounded_rectangle((32, 588, 508, 902), radius=28, fill="#110e24")
    heading = ImageFont.truetype(FONT, 34)
    body = ImageFont.truetype(FONT, 26)
    draw.multiline_text((56, 627), "\n".join(textwrap.wrap(title, 21)), font=heading, fill="white", spacing=8)
    draw.multiline_text((56, 738), "\n".join(textwrap.wrap(caption, 28)[:4]), font=body, fill="#dcc8ff", spacing=8)
    canvas.save(path)


def _template_photo(job, directory, scene_key=None):
    payload = job.quote.payload
    photo = None
    if scene_key or payload.get("input_key"):
        image = directory / "photo"
        _copy_object(scene_key or payload["input_key"], image, settings.GEMINI_MAX_INPUT_BYTES)
        with Image.open(image) as source:
            if source.width * source.height > 16_000_000:
                raise Image.DecompressionBombError
            photo = ImageOps.exif_transpose(source).convert("RGB")
            photo.thumbnail((2048, 2048) if payload.get("scenes") and payload["scenes"][0].get("canvas") else (452, 500))
    return photo


def _template(job, directory, voice):
    payload = job.quote.payload
    photo = _template_photo(job, directory)
    parts = textwrap.wrap(payload["narration"], width=66)
    manifest = []
    for index, scene in enumerate(payload["scenes"]):
        frame = directory / f"scene-{index}.png"
        caption = parts[index] if payload["subtitles"] and index < len(parts) else ""
        _slide(frame, index, scene["title"], caption, photo if scene["photo_slot"] else None)
        manifest.extend((f"file '{frame.name}'", f"duration {scene['duration_seconds']}"))
    manifest.append(f"file '{frame.name}'")
    _save(job, "assembling")
    listing = directory / "scenes.txt"
    listing.write_text("\n".join(manifest) + "\n", encoding="utf-8")
    video = directory / "output.mp4"
    _ffmpeg("-f", "concat", "-safe", 1, "-i", listing, "-i", voice,
            "-map", "0:v", "-map", "1:a", "-t", payload["duration"],
            "-r", 24, "-c:v", "libx264", "-threads", 2, "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", video)
    return _upload_video(job, video)


def _voice_cuts(lines, alignment, seconds, duration):
    """Return cumulative frame boundaries, matching the spoken text when timestamps exist."""
    text = " ".join(lines)
    total = round(duration * 24)
    cuts = [0]
    offset = 0
    for line in lines[:-1]:
        offset += len(line) + 1
        fraction = offset / len(text)
        try:
            if "".join(alignment["characters"]) == text:
                fraction = float(alignment["character_start_times_seconds"][offset]) / seconds
        except (KeyError, IndexError, ValueError, TypeError):
            pass
        if not 0 < fraction < 1:
            fraction = offset / len(text)
        remaining = len(lines) - len(cuts)
        cuts.append(min(total - remaining * 12, max(cuts[-1] + 12, round(fraction * total))))
    return cuts + [total]


def _template_speech(text, payload):
    request = speech_request(text, video_studio_voices.MODEL, payload.get("language_code", ""))
    tone = payload.get("voice_tone")
    if request["model_id"] == "eleven_multilingual_v2" and tone in video_studio_voices.STABILITY:
        request["voice_settings"] = {"stability": video_studio_voices.STABILITY[tone], "similarity_boost": .75}
    return request


def _continuous_template(job, directory, stage):
    payload = job.quote.payload
    voice = directory / "narration.wav"
    if stage == "speech_requested":
        # A timed-out request may have been billed. Never synthesize it twice.
        return fal.terminal(job)
    if stage in ("speech_ready", "assembling"):
        _copy_object(_audio_key(job), voice, MAX_AUDIO)
        cuts = job.provider_context["voice_cuts"]
    else:
        lines = [scene["narration"].strip() or scene["title"] for scene in payload["scenes"]]
        text = " ".join(lines)
        tone = payload.get("voice_tone", "")
        voice_id = video_studio_voices.choose(text, payload.get("voice_context", ""),
                                              language_code=payload.get("language_code", ""), tone=tone,
                                              profile=payload.get("voice_profile"), account_id=job.account_id)
        if not voice_id:
            return fal.terminal(job, rejected=True)
        _save(job, "speech_requested", narrator_id=voice_id)
        with requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
            params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
            json=_template_speech(text, payload),
            timeout=(5, 50), stream=True, allow_redirects=False,
        ) as response:
            if response.status_code != 200:
                raise ValueError("Speech request failed")
            response.raw.decode_content = True
            result = json.loads(storage.LimitedReader(response.raw, MAX_AUDIO).read())
        original = directory / "voice.mp3"
        original.write_bytes(base64.b64decode(result["audio_base64"], validate=True))
        raw = directory / "voice-raw.wav"
        _ffmpeg("-i", original, "-t", 90, "-ar", 44100, "-ac", 1, raw)
        with wave.open(str(raw), "rb") as audio:
            seconds = audio.getnframes() / audio.getframerate()
        target = payload["duration"]
        canvas = payload["scenes"][0].get("canvas")
        minimum = len(lines) * .5 if canvas else min(3, len(lines) * .55)
        if seconds < minimum or seconds >= 89 or (not canvas and seconds > target * 2):
            raise SpeechTooLong
        if canvas:
            # Scale all timestamp boundaries to the resulting WAV below.
            rate = payload.get("voice_rate", 1.0)
            if rate == 1.0:
                raw.replace(voice)
            else:
                _ffmpeg("-i", raw, "-af", f"atempo={rate:.6f}", voice)
        else:
            tempo = max(.9, seconds / target)
            _ffmpeg("-i", raw, "-af", f"atempo={tempo:.6f}", voice)
        with wave.open(str(voice), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
        cuts = _voice_cuts(lines, result.get("alignment"), seconds, duration)
        storage.client().upload_file(str(voice), settings.S3_BUCKET, _audio_key(job),
                                     ExtraArgs={"ContentType": "audio/wav"})
        _save(job, "speech_ready", voice_cuts=cuts)
    return _scene_template(job, directory, "speech_ready", narration=voice, cuts=cuts)


def _scene_template(job, directory, stage, *, narration=None, cuts=None):
    from .video_studio_stock import StockFootage
    payload = job.quote.payload
    scenes = payload["scenes"]
    index = len(scenes) if narration else job.provider_context.get("scenes_done", 0)
    if stage == "scene_speech_requested":
        # A timed-out synth may already have been billed.
        return fal.terminal(job)
    while index < len(scenes) and not scenes[index]["narration"]:
        index += 1
    if index < len(scenes):
        scene = scenes[index]
        voice = job.provider_context.get("narrator_id") or job.provider_context.get("last_voice")
        if not voice:
            voice = video_studio_voices.choose(
                " ".join(item["narration"] for item in scenes), payload.get("voice_context", ""),
                language_code=payload.get("language_code", ""), tone=payload.get("voice_tone", ""),
                profile=payload.get("voice_profile"), account_id=job.account_id,
            )
        if not voice:
            return fal.terminal(job, rejected=index == 0)
        _save(job, "scene_speech_requested", narrator_id=voice)
        _speech(job, scene["narration"], scene["duration_seconds"], directory, voice,
                key=_scene_audio_key(job, index), pause=.42)
        _save(job, "scene_speech_ready", scenes_done=index + 1, last_voice=voice)
        return {"state": "running", "id": "", "poll_after_seconds": 1}

    _save(job, "assembling")
    photo = _template_photo(job, directory)
    files = []
    category = payload.get("template_category", "")
    ratio = payload.get("aspect_ratio", "9:16")
    stock = StockFootage()
    selected = payload.get("stock_clips", [])
    for index, scene in enumerate(scenes):
        audio = directory / f"voice-{index}.wav"
        if narration:
            scene = dict(scene, duration_seconds=(cuts[index + 1] - cuts[index]) / 24)
            audio = None
        elif scene["narration"]:
            _copy_object(_scene_audio_key(job, index), audio, MAX_AUDIO)
        else:
            _ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", scene["duration_seconds"], audio)
        selected_photo = photo if scene["photo_slot"] else None
        if scene.get("canvas") and scene.get("photo_id") and scene["photo_id"] != payload.get("asset_id"):
            asset = services.source_asset(job.account, scene["photo_id"], "image", {})
            selected_photo = _template_photo(job, directory, asset.key)
        args = (_ffmpeg, directory, index, scene, audio, selected_photo, payload["subtitles"])
        slot = scene.get("stock_index", index)
        source = stock.fetch(scene, directory, selected[slot]) if 0 <= slot < len(selected) and selected_photo is None else None
        try:
            clip = video_studio_render.render_scene(*args, category=category, aspect_ratio=ratio, stock_clip=source)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if source is None:
                raise
            clip = video_studio_render.render_scene(*args, category=category, aspect_ratio=ratio)
        finally:
            if source is not None:
                source.unlink(missing_ok=True)
        files.append(f"file '{clip.name}'")
    listing = directory / "parts.txt"
    listing.write_text("\n".join(files) + "\n", encoding="utf-8")
    video = directory / "output.mp4"
    duration = cuts[-1] / 24 if narration else payload["duration"]
    video_studio_render.mix_score(_ffmpeg, listing, video, duration, payload.get("music", "studio_music"),
                                  narration=narration)
    output = _upload_video(job, video)
    _save(job, "stored", studio_output=output)
    return fal.terminal(job, output)


def _submit(job, kind, data):
    _save(job, "posting")
    with requests.post(
        f"{fal.QUEUE}/{ENDPOINTS[kind]}", headers={"Authorization": f"Key {settings.FAL_KEY}"},
        json=data, stream=True, timeout=(5, 30), allow_redirects=False,
    ) as response:
        if response.status_code not in (200, 201, 202):
            return fal.rejected_result(job, response, rejected=response.status_code < 500)
        identifier = fal.read_json(response).get("request_id")
    if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", identifier):
        return fal.terminal(job)
    _save(job, "queued", studio_request=identifier)
    return {"state": "running", "id": identifier, "poll_after_seconds": 5}


def _poll(job, kind, directory):
    identifier = job.provider_context["studio_request"]
    root = fal_catalog.queue_root(ENDPOINTS[kind])
    base = f"{fal.QUEUE}/{root}/requests/{identifier}"
    headers = {"Authorization": f"Key {settings.FAL_KEY}"}
    with requests.get(base + "/status", headers=headers, timeout=(5, 25), stream=True, allow_redirects=False) as response:
        if response.status_code in (400, 401, 403, 404, 422):
            return fal.rejected_result(job, response, stage="status")
        if response.status_code != 200:
            raise ValueError("Queue status unavailable")
        state = fal.read_json(response).get("status")
    if state in ("IN_QUEUE", "IN_PROGRESS"):
        return {"state": "running", "id": identifier, "poll_after_seconds": 5}
    if state != "COMPLETED":
        return fal.terminal(job)
    with requests.get(base, headers=headers, timeout=(5, 30), stream=True, allow_redirects=False) as response:
        if response.status_code in (400, 401, 403, 404, 422):
            return fal.rejected_result(job, response, stage="result")
        if response.status_code != 200:
            raise ValueError("Queue result unavailable")
        result = fal.read_json(response)
    if fal.content_blocked(result):
        return fal.blocked_result(job)
    if kind == "avatar":
        return fal.download(job, result)
    audio = result.get("audio")
    if not isinstance(audio, dict) or not isinstance(audio.get("url"), str):
        return fal.terminal(job)
    source = directory / "song.wav"
    with requests.get(fal.media_url(audio["url"]), timeout=(5, 30), stream=True, allow_redirects=False) as response, source.open("wb") as target:
        if response.status_code != 200:
            raise ValueError("Song download unavailable")
        shutil.copyfileobj(storage.LimitedReader(response.raw, MAX_AUDIO), target)
    return fal.terminal(job, _song_video(job, directory, source))


def _song_video(job, directory, source):
    video = directory / "output.mp4"
    _ffmpeg("-i", source, "-filter_complex",
            "[0:a]showwaves=s=540x960:mode=p2p:colors=0xb77aff|0x58c8ff:rate=24,format=yuv420p[v]",
            "-map", "[v]", "-map", "0:a", "-t", DURATIONS["song"],
            "-c:v", "libx264", "-threads", 2, "-preset", "veryfast", "-c:a", "aac",
            "-movflags", "+faststart", video)
    return _upload_video(job, video)


def advance(job):
    kind = job.quote.payload["video_studio_export"]
    stage = job.provider_context.get("studio_stage")
    try:
        if stage == "stored":
            return fal.terminal(job, job.provider_context["studio_output"])
        if job.created_at < timezone.now() - timedelta(minutes=30) or stage == "posting":
            return fal.terminal(job)
        payload = job.quote.payload
        with tempfile.TemporaryDirectory(prefix="motion-studio-") as temporary:
            directory = Path(temporary)
            if stage == "queued":
                result = _poll(job, kind, directory)
                if result["state"] == "succeeded":
                    _save(job, "stored", studio_output=result["output"])
                return result
            if kind == "song":
                return _submit(job, kind, {"tags": payload["prompt"], "lyrics": payload["lyrics"],
                                           "duration": DURATIONS[kind], "enable_safety_checker": True})
            if kind == "template" and payload.get("continuous_voiceover"):
                return _continuous_template(job, directory, stage)
            if kind == "template" and payload.get("scene_voiceover"):
                return _scene_template(job, directory, stage)
            if stage == "speech_requested":
                return fal.terminal(job)
            if stage in ("speech_ready", "assembling"):
                voice = directory / "voice.wav"
                if kind == "template":
                    _copy_object(_audio_key(job), voice, MAX_AUDIO)
            else:
                text = payload.get("narration", payload["prompt"])
                voice_id = video_studio_voices.choose(text, payload.get("voice_context", ""), kind,
                                                     language_code=payload.get("language_code", ""),
                                                     account_id=job.account_id)
                if not voice_id:
                    return fal.terminal(job, rejected=True)
                _save(job, "speech_requested", narrator_id=voice_id)
                voice = _speech(job, text, payload.get("duration", DURATIONS.get(kind)), directory, voice_id)
                _save(job, "speech_ready")
            if kind == "avatar":
                return _submit(job, kind, {"image_url": _signed(payload["input_key"]),
                                           "audio_url": _signed(_audio_key(job)), "resolution": "480P",
                                           "enable_safety_checker": True})
            output = _template(job, directory, voice)
            _save(job, "stored", studio_output=output)
            return fal.terminal(job, output)
    except Exception as error:
        # Provider exception text can include presigned URLs or private input.
        log.warning("studio_export_error job_id=%s stage=%s error_type=%s",
                    job.pk, job.provider_context.get("studio_stage"), type(error).__name__)
        if isinstance(error, (Problem, subprocess.SubprocessError, Image.UnidentifiedImageError,
                              Image.DecompressionBombError, SpeechTooLong)):
            result = fal.terminal(job)
            if isinstance(error, (Image.UnidentifiedImageError, Image.DecompressionBombError)):
                result["error_code"] = "invalid_reference"
            elif isinstance(error, SpeechTooLong):
                result["error_code"] = "speech_too_long"
            return result
        if (job.created_at < timezone.now() - timedelta(minutes=30)
                or job.provider_context.get("studio_stage") in ("posting", "speech_requested", "scene_speech_requested")):
            return fal.terminal(job)
        return {"state": "not_found"}
