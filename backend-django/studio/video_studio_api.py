"""Opt-in Template Video endpoints. Existing creation APIs remain on v1."""

from django.conf import settings
from rest_framework.response import Response

from . import authentication, services
from .errors import Problem
from .video_studio_access import preview_allowed
from . import video_studio_exports, video_studio_pixabay
from .video_studio_generation import create_trial_quote, remaining_trial, trial_eligible, trial_options
from .video_studio_plans import trial_limits, FREE_AVATAR_SECONDS, plan_catalogue, credit_usage, usage_note
from .video_studio_presets import additional_templates
from .video_studio_analysis import analyze
from .video_studio_language import NAMES, checked_language
from .video_studio_styles import TRACKS, match_template
from .video_studio_utils import prepare_template_preview, template_catalogue
from .views import Private, body, job_public, ok


# Each scene has its own shot ID, title, duration and optional user-photo slot.
TEMPLATES = {
    "weekend-in-jaipur": {
        "title": "Weekend in Jaipur",
        "category": "travel",
        "default_prompt": "Catch the morning flight to Jaipur. Walk through the pink gates of the old city. Climb to the fort before sunset. Save a postcard from the market. Stop for a warm kachori. Mark your favorite stop for the next trip.",
        "questions": (("destination", "Where are you going?"), ("highlight", "Which stop should viewers remember?")),
        "scenes": (
            ("ticket", "Jaipur awaits", 4, True),
            ("route", "Through the Pink City", 5, False),
            ("lookout", "The sunset climb", 5, True),
            ("postcard", "A market keepsake", 6, True),
            ("compass-extra", "A taste of Jaipur", 5, False),
            ("compass", "Until the next trip", 5, False),
        ),
    },
    "party-surprise": {
        "title": "Party Surprise",
        "category": "birthday",
        "default_prompt": "Surprise, Maya! Your friends are here to celebrate. The cake is ready. Close your eyes and make a wish. We have one more surprise. Happy birthday from all of us!",
        "questions": (
            ("recipient", "Who is celebrating?"),
            ("message", "What would you like to say?"),
            ("tone", "Should it feel heartfelt, playful, or festive?"),
        ),
        "scenes": (
            ("invitation", "Happy birthday!", 4, True),
            ("surprise", "Look who’s here!", 5, False),
            ("candles", "Cake and candles", 5, False),
            ("wishes", "Birthday wishes", 6, False),
            ("finale-extra", "Open your gift", 5, False),
            ("finale", "Here’s to you!", 5, True),
        ),
    },
    "new-hire-onboarding": {
        "title": "New Hire Onboarding",
        "category": "training",
        "default_prompt": "Welcome to the team! Meet your trainer first. Pick up your access badge. Then open your first-day checklist. Start with a small task. Ask your team lead if you need help.",
        "questions": (
            ("company", "What is the company or team name?"),
            ("checklist", "What should people do on their first day?"),
            ("contact", "Who can help with questions?"),
        ),
        "scenes": (
            ("welcome", "You belong here", 4, False),
            ("trainer", "Meet your trainer", 5, True),
            ("workplace", "Your first badge", 5, False),
            ("checklist", "First-day checklist", 6, False),
            ("contact-extra", "Your first task", 5, False),
            ("contact", "Where to get help", 5, False),
        ),
    },
    "company-introduction": {
        "title": "Company Introduction",
        "category": "corporate",
        "default_prompt": "Meet the people behind our work. We help good ideas get off the ground. We build tools for your team. Your customers get a simpler experience. Watch a short demonstration. Tell us what you want to build.",
        "questions": (
            ("company", "What is the company name?"),
            ("offering", "What do you offer?"),
            ("audience", "Who is this video for?"),
            ("action", "What should viewers do next?"),
        ),
        "scenes": (
            ("brand", "Behind the work", 4, True),
            ("team", "Meet the team", 5, False),
            ("offering", "What we offer", 6, False),
            ("customers", "Who we serve", 5, False),
            ("next-step-extra", "See the demo", 5, False),
            ("next-step", "Let’s build together", 5, False),
        ),
    },
}
TEMPLATES.update(additional_templates())


class VideoStudioAPI(Private):
    def initial(self, request, *args, **kwargs):
        if not settings.VIDEO_STUDIO_ENABLED:
            raise Problem("Video Studio is unavailable.", 404)
        super().initial(request, *args, **kwargs)
        browser = isinstance(request.auth, dict) and bool(request.auth.get("web_session"))
        if not preview_allowed(request.user, browser=browser):
            raise Problem("Video Studio is unavailable.", 404)


class StockSearch(VideoStudioAPI):
    def post(self, request):
        data = body(request, ("query",))
        return ok(results=video_studio_pixabay.search(request.user, data.get("query")))


class Templates(VideoStudioAPI):
    def get(self, request):
        category = request.query_params.get("category", "")
        return ok(pixabay=bool(settings.PIXABAY_API_KEY), **template_catalogue(TEMPLATES, category))


class TemplateAnalysis(VideoStudioAPI):
    def post(self, request):
        authentication.rate_limit("studio-analysis:" + str(request.user.pk), 30)
        data = body(request, ("prompt", "category", "language_code", "canvas"))
        prompt = data.get("prompt", "")
        if not isinstance(prompt, str) or len(prompt) > 330 or "\x00" in prompt:
            raise Problem("Enter a script of up to 330 characters.")
        return ok(**analyze(TEMPLATES, data.get("category", ""), prompt.strip(), request.user, data.get("language_code", ""), data.get("canvas") is True))


class Plans(VideoStudioAPI):
    def get(self, request):
        options = trial_options() if trial_eligible(request.user) else {}
        remaining = remaining_trial(request.user)
        from .video_studio_plans import assigned_plan, comparison, monthly_checkout
        tier = assigned_plan(request.user)
        if tier and tier != "free":
            options = {}
        details = {"credit_usage": credit_usage(request.user)} if not tier and request.query_params.get("usage") == "1" else {}
        if tier:
            details = {"plan_mode": comparison(request.user, tier, remaining)}
        return ok(
            **details,
            languages=NAMES, currency="INR", billing_period="month", checkout_enabled=monthly_checkout(request.user),
            plans=plan_catalogue(), free_avatar_max_seconds=0 if tier == "free" else FREE_AVATAR_SECONDS,
            generation={
                "exports": {kind: bool(video_studio_exports.export_cost(kind)) for kind in video_studio_exports.TITLES},
                "genai": {kind: durations for kind, (_, durations) in video_studio_exports.genai_options(request.user).items()},
            },
            free_allowances=[
                {"id": key, "included": count, "remaining": remaining[key],
                 "available": bool(count and options.get(key))}
                for key, count in trial_limits(request.user).items()
            ],
            trial_options={
                key: [value for value in values if value <= remaining[key]]
                for key, values in options.items()
            },
        )


class TrialQuote(VideoStudioAPI):
    def post(self, request):
        authentication.rate_limit("video-studio-quote:" + str(request.user.pk), 20)
        data = body(request, ("kind", "prompt", "duration_seconds", "aspect_ratio"))
        quote = create_trial_quote(request.user, data.get("kind"), data)
        return ok(id=str(quote.pk), language_code=quote.payload.get("language_code", ""), aspect_ratio=quote.payload.get("aspect_ratio", ""), credits=quote.charge_paise, expires_at=quote.expires_at)


class TrialJobs(VideoStudioAPI):
    def post(self, request):
        data = body(request, ("quote_id",))
        job, created = services.submit_job(
            request.user, data.get("quote_id"), request.headers.get("Idempotency-Key"), studio_only=True,
        )
        return Response({"ok": True, **job_public(job)}, status=202 if created else 200)


class TemplatePreview(VideoStudioAPI):
    def post(self, request, slug):
        template = TEMPLATES.get(slug)
        if template is None:
            raise Problem("Video template is unavailable.", 404)
        data = body(request, ("prompt", "answers", "photo_id", "titles", "language_code"))
        return ok(**prepare_template_preview(request.user, slug, template, data))


class StudioQuote(VideoStudioAPI):
    def post(self, request):
        authentication.rate_limit("video-studio-quote:" + str(request.user.pk), 20)
        data = body(request, ("kind", "prompt", "category", "template_id", "titles", "canvas", "voice_pace", "voice_tone", "voice_profile", "scene_edits", "language_code", "aspect_ratio", "photo_id", "answers", "mode", "style",
                              "stock_tokens", "focus", "duration_seconds", "subtitles", "lyrics", "consent", "trial", "sample"))
        checked_language(data.get("language_code", ""))
        kind = data.get("kind")
        if kind == "genai":
            if data.get("trial") is True:
                style = data.get("style")
                prompt = data.get("prompt")
                mode = data.get("mode")
                if mode not in ("image", "motion") or not isinstance(style, str) or style not in video_studio_exports.GENAI_STYLES:
                    raise Problem("Choose an output type and style.")
                if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 500:
                    raise Problem("Enter a prompt up to 500 characters.")
                request_data = {"prompt": f"{video_studio_exports.GENAI_STYLES[style]}. {prompt.strip()}"}
                focus = data.get("focus", "")
                if not isinstance(focus, str) or len(focus) > 120:
                    raise Problem("Keep the visual direction under 120 characters.")
                if focus.strip():
                    request_data["prompt"] += f" Visual focus: {focus.strip()}"
                if mode == "motion":
                    request_data["duration_seconds"] = data.get("duration_seconds")
                quote = create_trial_quote(request.user, "images" if mode == "image" else "motion_seconds", request_data)
            else:
                quote = video_studio_exports.create_genai_quote(request.user, data)
            duration = quote.payload["units"] if quote.payload["kind"] == "video" else None
        elif isinstance(kind, str) and kind in video_studio_exports.TITLES:
            storyboard = None
            if kind == "template":
                slug = data.get("template_id")
                if slug == "auto":
                    try:
                        slug = match_template(TEMPLATES, data.get("prompt"), data.get("category", ""))
                    except ValueError as exc:
                        raise Problem(str(exc)) from exc
                if not isinstance(slug, str) or slug not in TEMPLATES:
                    raise Problem("Choose a video template.")
                storyboard = prepare_template_preview(
                    request.user, slug, TEMPLATES[slug], {key: data[key] for key in ("prompt", "answers", "photo_id", "titles", "canvas", "voice_pace", "scene_edits", "language_code") if key in data},
                )
                storyboard["stock_clips"] = video_studio_pixabay.resolve(request.user, data.get("stock_tokens", []))
                if data.get("canvas") is True and storyboard["stock_clips"]:
                    edits = data.get("scene_edits", [])
                    for i, scene in enumerate(storyboard["scenes"]):
                        slot = edits[i].get("stock_index", i) if edits else i
                        if type(slot) is not int or not -1 <= slot < 12:
                            raise Problem("Invalid stock clip position.")
                        scene["stock_index"] = slot if slot < len(storyboard["stock_clips"]) else -1
                storyboard["template_category"] = TEMPLATES[slug]["category"]
                for scene in storyboard["scenes"]:
                    if not scene["narration"].strip():
                        scene["narration"] = scene["title"]
                if len(" ".join(s["narration"] for s in storyboard["scenes"])) > 330:
                    raise Problem("Shorten the narration to 330 characters.")
            quote = video_studio_exports.create_quote(request.user, kind, data, storyboard)
            duration = storyboard["duration_seconds"] if storyboard else video_studio_exports.DURATIONS[kind]
        else:
            raise Problem("Choose a Video Studio creation type.")
        previews = {}
        if kind == "template" and data.get("canvas") is True:
            from .video_studio_cards import thumbnail
            hd = request.query_params.get("preview") == "hd"
            previews = {s["picture"]: thumbnail(s["picture"], hd) for s in storyboard["scenes"]}
        return ok(id=str(quote.pk), plan_usage=usage_note(quote.payload), artwork=previews, language_code=quote.payload.get("language_code", ""), aspect_ratio=quote.payload.get("aspect_ratio", ""), credits=quote.charge_paise, expires_at=quote.expires_at,
                  duration_seconds=duration, model=quote.rate.title if kind != "genai" else "AI Image" if duration is None else "AI Motion",
                  selection=f'{TEMPLATES[slug]["title"]} / {TRACKS[storyboard["music"]]}' if kind == "template" else "",
                  scenes=storyboard["scenes"] if kind == "template" else [])
