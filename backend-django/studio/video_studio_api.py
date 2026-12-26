"""Opt-in Template Video endpoints. Existing creation APIs remain on v1."""

from django.conf import settings
from rest_framework.response import Response

from . import authentication, services
from .errors import Problem
from .video_studio_access import preview_allowed
from . import video_studio_exports
from .video_studio_generation import create_trial_quote, remaining_trial, trial_eligible, trial_options
from .video_studio_plans import FREE_ALLOWANCES, FREE_AVATAR_SECONDS, plan_catalogue
from .video_studio_presets import additional_templates
from .video_studio_utils import prepare_template_preview, template_catalogue
from .views import Private, body, job_public, ok


# Each scene has its own shot ID, title, duration and optional user-photo slot.
TEMPLATES = {
    "party-surprise": {
        "title": "Party Surprise",
        "category": "birthday",
        "default_prompt": "Surprise, Maya! Happy birthday from all of us. Make a wish, enjoy the cake, and get ready for a year full of good stories. We’re so glad we get to celebrate with you.",
        "questions": (
            ("recipient", "Who is celebrating?"),
            ("message", "What would you like to say?"),
            ("tone", "Should it feel heartfelt, playful, or festive?"),
        ),
        "scenes": (
            ("invitation", "The invitation", 4, True),
            ("surprise", "Surprise entrance", 5, False),
            ("candles", "Cake and candles", 5, False),
            ("wishes", "Birthday wishes", 6, False),
            ("finale", "Confetti finale", 5, True),
        ),
    },
    "new-hire-onboarding": {
        "title": "New Hire Onboarding",
        "category": "training",
        "default_prompt": "Welcome to the team! Start by meeting your trainer, picking up your access badge, and opening your first-day checklist. If you get stuck, ask your team lead. We’re glad you’re here.",
        "questions": (
            ("company", "What is the company or team name?"),
            ("checklist", "What should people do on their first day?"),
            ("contact", "Who can help with questions?"),
        ),
        "scenes": (
            ("welcome", "Welcome title", 4, False),
            ("trainer", "Meet your trainer", 5, True),
            ("workplace", "Workplace overview", 5, False),
            ("checklist", "First-day checklist", 6, False),
            ("contact", "Where to get help", 5, False),
        ),
    },
    "company-introduction": {
        "title": "Company Introduction",
        "category": "corporate",
        "default_prompt": "Meet the people behind our work. We help teams turn their ideas into practical tools, from the first conversation to the final launch. Get in touch to tell us what you’re building.",
        "questions": (
            ("company", "What is the company name?"),
            ("offering", "What do you offer?"),
            ("audience", "Who is this video for?"),
            ("action", "What should viewers do next?"),
        ),
        "scenes": (
            ("brand", "Brand introduction", 4, True),
            ("team", "Meet the team", 5, False),
            ("offering", "What we offer", 6, False),
            ("customers", "Who we serve", 5, False),
            ("next-step", "Next steps", 5, False),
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


class Templates(VideoStudioAPI):
    def get(self, request):
        category = request.query_params.get("category", "")
        return ok(**template_catalogue(TEMPLATES, category))


class Plans(VideoStudioAPI):
    def get(self, request):
        options = trial_options() if trial_eligible(request.user) else {}
        remaining = remaining_trial(request.user)
        return ok(
            currency="INR", billing_period="month", checkout_enabled=False,
            plans=plan_catalogue(), free_avatar_max_seconds=FREE_AVATAR_SECONDS,
            generation={
                "exports": {kind: bool(video_studio_exports.export_cost(kind)) for kind in video_studio_exports.TITLES},
                "genai": {kind: durations for kind, (_, durations) in video_studio_exports.genai_options(request.user).items()},
            },
            free_allowances=[
                {"id": key, "included": count, "remaining": remaining[key],
                 "available": bool(options.get(key))}
                for key, count in FREE_ALLOWANCES.items()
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
        return ok(id=str(quote.pk), credits=quote.charge_paise, expires_at=quote.expires_at)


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
        data = body(request, ("prompt", "answers", "photo_id"))
        return ok(**prepare_template_preview(request.user, slug, template, data))


class StudioQuote(VideoStudioAPI):
    def post(self, request):
        authentication.rate_limit("video-studio-quote:" + str(request.user.pk), 20)
        data = body(request, ("kind", "prompt", "template_id", "photo_id", "answers", "mode", "style",
                              "focus", "duration_seconds", "subtitles", "lyrics", "consent", "trial", "sample"))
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
                if not isinstance(slug, str) or slug not in TEMPLATES:
                    raise Problem("Choose a video template.")
                storyboard = prepare_template_preview(
                    request.user, slug, TEMPLATES[slug], {key: data[key] for key in ("prompt", "answers", "photo_id") if key in data},
                )
                storyboard["template_category"] = TEMPLATES[slug]["category"]
            quote = video_studio_exports.create_quote(request.user, kind, data, storyboard)
            duration = storyboard["duration_seconds"] if storyboard else video_studio_exports.DURATIONS[kind]
        else:
            raise Problem("Choose a Video Studio creation type.")
        return ok(id=str(quote.pk), credits=quote.charge_paise, expires_at=quote.expires_at,
                  duration_seconds=duration, model=quote.rate.title if kind != "genai" else "AI Image" if duration is None else "AI Motion",
                  scenes=storyboard["scenes"] if kind == "template" else [])
