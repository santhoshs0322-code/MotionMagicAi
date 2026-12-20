"""Pinned fal contracts. Clients can select a rate, never a provider endpoint.

Schemas: https://fal.ai/api/openapi/queue/openapi.json?endpoint_id=<endpoint>
Duration contracts reviewed 2026-11-04. Prices are deployment configuration, not provider guesses.
Safety controls verified against all 24 endpoint schemas on 2026-11-06.
"""
import math

KLING_ROOT = "fal-ai/kling-video"
PIXVERSE_ROOT = "fal-ai/pixverse"

RATIOS = ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]
MODELS = {
    "qwen-image": dict(title="Qwen Image", text="fal-ai/qwen-image", edit="fal-ai/qwen-image-edit", sizes=["720p", "1080p"], family="qwen"),
    "gpt-image-2-5-s": dict(title="GPT Image 2.5 Sunburst", text="openai/gpt-image-2.5/sunburst/text-to-image", edit="openai/gpt-image-2.5/sunburst/edit", sizes=["1K", "2K"], family="gpt"),
    "gpt-image-2-5-f": dict(title="GPT Image 2.5 Flare", text="openai/gpt-image-2.5/flare/text-to-image", edit="openai/gpt-image-2.5/flare/edit", sizes=["1K", "2K"], family="gpt"),
    "gpt-image-2": dict(title="GPT Image 2", text="openai/gpt-image-2", edit="openai/gpt-image-2/edit", sizes=["1K", "2K"], family="gpt"),
    "nano-banana": dict(title="Nano Banana", text="fal-ai/nano-banana", edit="fal-ai/nano-banana/edit", sizes=["1K"], family="nano"),
    "seedream-5-pro": dict(title="Seedream 5 Pro", text="bytedance/seedream/v5/pro/text-to-image", edit="bytedance/seedream/v5/pro/edit", sizes=["1K", "2K"], family="seedream_pro"),
    "seedream-5-lite": dict(title="Seedream 5 Lite", text="bytedance/seedream/v5/lite/text-to-image", edit="bytedance/seedream/v5/lite/edit", sizes=["2K"], family="seedream_lite"),
    "seedream-4-5": dict(title="Seedream 4.5", text="fal-ai/bytedance/seedream/v4.5/text-to-image", edit="fal-ai/bytedance/seedream/v4.5/edit", sizes=["2K"], family="seedream_45"),
    "z-image-turbo": dict(title="Z-Image Turbo", text="fal-ai/z-image/turbo", edit="fal-ai/z-image/turbo/image-to-image", sizes=["1K", "2K"], family="zimage"),
    "kling-3-omni": dict(title="Kling O3", family="kling", sizes=["720p", "1080p"]),
    "kling-o3-reference": dict(title="Kling O3 Story Reference", family="kling_reference", sizes=["1080p"]),
    "kling-o3-edit": dict(title="Kling O3 Video Edit", family="kling_edit", sizes=["1080p"]),
    "pixverse-v6": dict(title="PixVerse V6", family="pixverse", sizes=["360p", "540p", "720p", "1080p"]),
}
PHOTO_TOOLS = {
    "photo-upscale-2x": dict(title="Photo Upscale · 2×", endpoint="fal-ai/seedvr/upscale/image", effect="upscale", factor=2),
    "photo-upscale-4x": dict(title="Photo Upscale · 4×", endpoint="fal-ai/seedvr/upscale/image", effect="upscale", factor=4),
    "photo-portrait-restore": dict(title="Portrait Restore", endpoint="fal-ai/codeformer", effect="portrait"),
    "photo-background-remove": dict(title="Background Removal", endpoint="fal-ai/imageutils/rembg", effect="background"),
    "photo-filter-film": dict(title="Film Filter", endpoint="fal-ai/image-apps-v2/photography-effects", effect="filter", filter="film"),
    "photo-filter-vintage": dict(title="Vintage Filter", endpoint="fal-ai/image-apps-v2/photography-effects", effect="filter", filter="vintage_film"),
    "photo-filter-sepia": dict(title="Sepia Filter", endpoint="fal-ai/image-apps-v2/photography-effects", effect="filter", filter="sepia_tone"),
    "photo-filter-golden-hour": dict(title="Golden Hour Filter", endpoint="fal-ai/image-apps-v2/photography-effects", effect="filter", filter="golden_hour"),
    "photo-object-remove": dict(title="Remove Object", endpoint="fal-ai/image-editing/object-removal", effect="object-remove"),
    "photo-background-change": dict(title="Change Background", endpoint="fal-ai/image-editing/background-change", effect="background-change"),
}
PROVIDER_MODELS = {"fal:" + name for name in MODELS | PHOTO_TOOLS}
LAUNCH_MODELS = PROVIDER_MODELS - {"fal:nano-banana"}


def queue_root(endpoint):
    return "/".join(endpoint.split("/", 2)[:2])


# fal looks up queued requests on the app root. Build the allowlist from the
# same pinned routes used at submission so new image tools can be reconciled.
QUEUE_ROOTS = frozenset(
    {KLING_ROOT, PIXVERSE_ROOT}
    | {queue_root(model[mode]) for model in MODELS.values() for mode in ("text", "edit") if mode in model}
    | {queue_root(tool["endpoint"]) for tool in PHOTO_TOOLS.values()}
)


def variants():
    for name, model in MODELS.items():
        video = model["family"] in ("kling", "kling_reference", "kling_edit", "pixverse")
        for size in model["sizes"]:
            for sound in ([False, True] if video else [None]):
                suffix = ("-audio" if sound else "-silent") if video else ""
                slug = f"{name}-{size.lower()}{suffix}"
                cost_env = "FAL_" + slug.replace("-", "_").upper() + ("_COST_PAISE_PER_SECOND" if video else "_COST_PAISE")
                config = {"provider": "fal", "app_model_id": name, "aspect_ratios": RATIOS if not video else ["16:9", "9:16", "1:1"], "input_modes": ["text", "image_and_text"]}
                if video:
                    config.update(resolution=size, durations=list(range(1 if model["family"] == "pixverse" else 3, 16)), generated_audio=sound, image_aspect_ratio="source")
                    if model["family"] in ("kling_reference", "kling_edit"):
                        config.update(input_modes=["video_and_text"], reference_video=True, max_reference_images=4,
                                      duration_from_source=model["family"] == "kling_edit",
                                      workflow="edit_video" if model["family"] == "kling_edit" else "new_scene")
                else:
                    config.update(image_size=size, output_count=1)
                    if model["family"] == "gpt":
                        config["quality"] = "high"
                yield slug, model, config, cost_env
    for name, tool in PHOTO_TOOLS.items():
        model = {"title": tool["title"], "family": "photo_tool"}
        config = {"provider": "fal", "app_model_id": name, "photo_tool": tool["effect"],
                  "photo_tool_options": {key: value for key, value in tool.items() if key in ("factor", "filter")},
                  "input_modes": ["image_and_text"], "aspect_ratios": ["1:1"], "image_size": "1K",
                  "output_count": 1, "max_reference_images": 0}
        yield name, model, config, "FAL_" + name.replace("-", "_").upper() + "_COST_PAISE"


def dimensions(size, ratio):
    # Area-based sizes, rounded to 16px for GPT; satisfy Seedream's native bounds.
    edge = {"720p": 720, "1080p": 1080, "1K": 1024, "2K": 2048}[size]
    width, height = map(int, ratio.split(":"))
    return {"width": round(edge * math.sqrt(width / height) / 16) * 16,
            "height": round(edge * math.sqrt(height / width) / 16) * 16}


def request(payload, source_url=None, reference_urls=None):
    name = payload["model"].removeprefix("fal:")
    if name in PHOTO_TOOLS:
        if not source_url or reference_urls:
            raise ValueError("Photo tools require exactly one uploaded source image")
        tool = PHOTO_TOOLS[name]
        body = {"image_url": source_url}
        if tool["effect"] == "upscale":
            body.update(upscale_mode="factor", upscale_factor=tool["factor"], enable_safety_checker=True)
        elif tool["effect"] == "portrait":
            body.update(fidelity=0.5, upscale_factor=2, face_upscale=True)
        elif tool["effect"] == "filter":
            body.update(effect_type=tool["filter"], aspect_ratio="1:1")
        elif tool["effect"] in ("object-remove", "background-change"):
            prompt = payload["prompt"].strip()
            if not prompt:
                raise ValueError("Describe the object or choose a background.")
            body.update(prompt=prompt, safety_tolerance="1")
        return tool["endpoint"], body
    model = MODELS[name]
    config = payload["config"]
    size = config.get("image_size", config.get("resolution"))
    ratio = payload["aspect_ratio"]
    if size not in model["sizes"] or ratio not in config["aspect_ratios"]:
        raise ValueError("Unsupported fal settings")
    family = model["family"]
    reference_urls = reference_urls or []
    if reference_urls and (family not in ("kling_reference", "kling_edit") or len(reference_urls) > 4):
        raise ValueError("This model does not support these reference photos")
    # Enforce provider-supported safety here, never from a client or rate override.
    # Nano exposes tolerance (1 = strictest); every other pinned endpoint exposes a checker.
    safety = {"safety_tolerance": "1"} if family == "nano" else {"enable_safety_checker": True}
    body = {"prompt": payload["prompt"], **safety}
    if family in ("kling", "kling_reference", "kling_edit", "pixverse"):
        duration, sound = payload["units"], payload["generated_audio"]
        if duration not in config["durations"] or sound is not config["generated_audio"]:
            raise ValueError("Video settings differ from the priced variant")
        mode = "image-to-video" if source_url else "text-to-video"
        if family in ("kling_reference", "kling_edit"):
            if not source_url:
                raise ValueError("Kling story reference needs a video")
            endpoint = KLING_ROOT + "/o3/pro/video-to-video/" + ("edit" if family == "kling_edit" else "reference")
            body.update(video_url=source_url, keep_audio=sound)
            if family == "kling_reference":
                body.update(duration=str(duration), aspect_ratio=ratio)
            if reference_urls:
                body["image_urls"] = reference_urls
        elif family == "kling":
            tier = "standard" if size == "720p" else "pro"
            endpoint = f"{KLING_ROOT}/o3/{tier}/{mode}"
            body.update(duration=str(duration), generate_audio=sound)
        else:
            endpoint = f"{PIXVERSE_ROOT}/v6/{mode}"
            body.update(duration=duration, resolution=size, generate_audio_switch=sound, generate_multi_clip_switch=False)
        # Both providers derive I2V geometry from the input image, not a ratio parameter.
        if source_url and family not in ("kling_reference", "kling_edit"):
            body["image_url"] = source_url
        elif not source_url:
            body["aspect_ratio"] = ratio
        return endpoint, body
    endpoint = model["edit"] if source_url else model["text"]
    body.update(num_images=1, sync_mode=False)
    if source_url:
        body["image_url" if family in ("qwen", "zimage") else "image_urls"] = source_url if family in ("qwen", "zimage") else [source_url]
    if family == "nano":
        body.update(aspect_ratio=ratio, output_format="png", limit_generations=True)
    else:
        body.update(image_size=dimensions(size, ratio))
        if family != "seedream_45":
            body["output_format"] = "png"
        if family == "gpt":
            body["quality"] = "high"
        if family in ("seedream_lite", "seedream_45"):
            body["max_images"] = 1
        if family == "seedream_lite":
            body.update(sequential_image_generation="disabled", return_byteplus_urls=False)
    return endpoint, body
