from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .authentication import issue_token
from .models import Account, Asset, Job, Quote, Rate
from .video_studio_exports import _continuous_template, _scene_template, _voice_cuts
from .video_studio_voices import choose


@override_settings(VIDEO_STUDIO_ENABLED=True, VIDEO_STUDIO_TESTER_EMAILS=frozenset({"user@example.test"}))
class VideoStudioAPITests(TestCase):
    base_url = "/api/v2/video-studio/templates"

    def setUp(self):
        cache.clear()
        self.account = Account.objects.create(google_sub="video-studio-user", email="user@example.test")
        self.other = Account.objects.create(google_sub="video-studio-other", email="other@example.test")
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(self.account))

    @override_settings(VIDEO_STUDIO_ENABLED=False)
    def test_flag_hides_new_routes_without_disabling_existing_wallet(self):
        self.assertEqual(self.api.get(self.base_url).status_code, 404)
        self.assertEqual(self.api.post(self.base_url + "/party-surprise/preview", {}, format="json").status_code, 404)
        self.assertEqual(self.api.get("/api/v1/wallet").status_code, 200)

    def test_catalogue_requires_auth_and_reports_filtered_counts(self):
        self.assertEqual(APIClient().get(self.base_url).status_code, 401)
        response = self.api.get(self.base_url, {"category": "training"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_count"], 140)
        self.assertEqual(response.data["filtered_count"], 20)
        self.assertEqual(response.data["templates"][0]["id"], "new-hire-onboarding")

    @override_settings(OPENAI_API_KEY="")
    def test_other_category_matches_subjects_and_preserves_custom_topics(self):
        for prompt, slug in (("Adopting a puppy", "pet-adoption"), ("A quiet bedtime tale", "bedtime-tale"),
                             ("How lighthouses work", "custom-story")):
            response = self.api.post(self.base_url + "/analyze", {
                "category": "other", "prompt": prompt, "canvas": True}, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["template_id"], slug)
            self.assertEqual(len(response.data["inputs"]), 20)
            self.assertGreaterEqual(len(response.data["titles"]), 4)
            if slug == "custom-story":
                self.assertIn(prompt, response.data["script"])

    def test_canvas_photo_coordinates_and_rotation(self):
        from PIL import Image
        from .video_studio_cards import frame_photo

        image = Image.new("RGB", (120, 60), "red")
        image.paste("blue", (60, 0, 120, 60))
        for width, height in ((90, 160), (160, 90), (120, 120)):
            frame = dict(mode="fit", x=.2, y=-.1, zoom=.5, rotation=90)
            canvas = frame_photo(image, (width, height), frame)
            cx, cy = round(width * .7), round(height * .4)
            self.assertEqual(canvas.getpixel((cx, cy-6)), (255, 0, 0))
            self.assertEqual(canvas.getpixel((cx, cy+6)), (0, 0, 255))
            self.assertEqual(canvas.getpixel((1, 1)), (20, 19, 46))
            frame.update(mode="fill", x=0, y=0, zoom=1, rotation=0)
            canvas = frame_photo(image, (width, height), frame)
            self.assertEqual(canvas.getpixel((0, 0)), (255, 0, 0))
            self.assertEqual(canvas.getpixel((width-1, height-1)), (0, 0, 255))

    def test_card_layouts_render_in_all_formats(self):
        from PIL import Image
        from . import video_studio_cards as cards, video_studio_render as render

        photo = Image.new("RGB", (210, 340), "teal")
        for category in cards.TAGS:
            for design in cards.LAYOUTS:
                for ratio, size in render.FORMATS.items():
                    with self.subTest(category=category, design=design, ratio=ratio):
                        scene = {"picture": category + "-0", "design": design, "title": "A day to remember"}
                        paper, layer = cards.compose(
                            scene, size, "Share this moment with your friends.",
                            photo if ratio == "16:9" else None, render._wrap, category, render.PALETTES[category],
                        )
                        self.assertEqual(paper.size, size)
                        self.assertTrue(layer.getbbox())

    def test_each_category_has_twenty_complete_animated_scripts(self):
        from .video_studio_api import TEMPLATES
        from .video_studio_utils import prepare_template_preview

        from .video_studio_cards import choose_cards
        catalogue = self.api.get(self.base_url).data
        self.assertEqual([item["count"] for item in catalogue["categories"]], [20] * 7)
        for slug, template in TEMPLATES.items():
            preview = prepare_template_preview(self.account, slug, template, {})
            first = preview["scenes"]
            second = [dict(row) for row in first]
            choose_cards(second, template["category"], first)
            self.assertNotEqual(first[0]["design"], second[0]["design"])
            self.assertEqual(len({s["picture"] for s in first + second}), 12)
            assets = Path(__file__).parent
            self.assertTrue((assets / (preview["music"] + ".mp3")).is_file())
            self.assertEqual(len({row["animation"] for row in preview["scenes"]}), 6)
            for row in preview["scenes"]:
                self.assertTrue(row["narration"])
                self.assertTrue((assets / "motion" / (row["animation"] + ".mp4")).is_file())

    @override_settings(OPENAI_API_KEY="fake")
    def test_category_analysis_to_named_storyboard(self):
        import json
        plan = dict(template_id="birthday-wishes", recipient="Priya", ask=["message"], photo=False,
                    lines=["Happy birthday, [name]!", "We miss you.", "Make a wish.", "Enjoy today.",
                           "Have some cake.", "See you soon!"],
                    titles=["Celebrate", "We miss you", "A wish", "Today", "Cake time", "See you soon"])
        with patch("studio.video_studio_analysis.requests.post") as post:
            post.return_value.__enter__.return_value.iter_content.return_value = [
                json.dumps({"status": "completed", "output": [{"type": "message", "content": [
                    {"type": "output_text", "text": json.dumps(plan)}]}]}).encode()]
            result = self.api.post(self.base_url + "/analyze", {
                "category": "birthday", "prompt": "Birthday for Priya"}, format="json").data
            self.assertFalse(post.call_args.kwargs["json"]["store"])
        self.assertEqual(result["source"], "llm")
        self.assertEqual(len(result["inputs"]), 20)
        self.assertFalse(result["inputs"]["birthday-wishes"]["photo_label"])
        preview = self.api.post(self.base_url + "/birthday-wishes/preview", {
            "prompt": result["script"], "answers": {"recipient": result["recipient"]},
            "titles": result["titles"]}, format="json").data
        self.assertEqual(preview["scenes"][0]["title"], "Happy birthday, Priya!")
        self.assertEqual(preview["scenes"][0]["narration"], "Happy birthday, Priya!")
        self.assertEqual(preview["scenes"][1]["title"], "We miss you")

    @override_settings(OPENAI_API_KEY="fake")
    def test_analysis_fallback_and_default_name(self):
        import requests
        with patch("studio.video_studio_analysis.requests.post", side_effect=requests.Timeout):
            result = self.api.post(self.base_url + "/analyze", {
                "category": "birthday", "prompt": "Beach holiday"}, format="json").data
        self.assertEqual(result["source"], "template")
        self.assertEqual(result["category"], "birthday")
        self.assertEqual(self.api.post(self.base_url + "/analyze", {"category": "bad"}, format="json").status_code, 400)
        preview = self.api.post(self.base_url + "/birthday-wishes/preview", {}, format="json")
        self.assertEqual(preview.data["scenes"][0]["title"], "Happy birthday, Maya!")

    def test_analysis_is_optional_private_and_does_not_create_jobs_or_quotes(self):
        url = self.base_url + "/analyze"
        self.assertIn(APIClient().post(url, {}, format="json").status_code, (401, 403))
        self.assertEqual(self.api.post(url, {"prompt": "x" * 331}, format="json").status_code, 400)
        for script, expected in [
            ("", "creator-reel"), ("Cricket champions", "creator-reel"),
            ("Birthday party invitation", "birthday-party-invite"),
            ("Wedding invitation", "wedding-invitation"),
            ("Beach holiday", "beach-escape"), ("Safety training", "safety-briefing"),
            ("Corporate product launch", "product-launch"), ("Podcast interview", "podcast-preview"),
        ]:
            result = self.api.post(url, {"prompt": script}, format="json")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data["template_id"], expected, script)
        self.assertFalse(Quote.objects.exists())
        self.assertFalse(Job.objects.exists())

    @override_settings(OPENAI_API_KEY="")
    def test_short_brief_falls_back_to_a_complete_script_in_each_category(self):
        for category in ("birthday", "travel", "celebration", "social", "training", "corporate"):
            brief = "Create a short clip without photos"
            plan = self.api.post(self.base_url + "/analyze", {
                "prompt": brief, "category": category,
            }, format="json").data
            self.assertEqual(plan["category"], category)
            self.assertNotIn(brief, plan["script"])
            fields = plan["inputs"][plan["template_id"]]
            self.assertFalse(fields["photo_label"])
            self.assertLessEqual(len(fields["questions"]), 3)
            preview = self.api.post(self.base_url + "/" + plan["template_id"] + "/preview",
                                    {"prompt": plan["script"]}, format="json").data
            self.assertTrue(all(scene["narration"] for scene in preview["scenes"]))

    def test_analysis_only_asks_for_missing_details(self):
        def fields(script):
            result = self.api.post(self.base_url + "/analyze", {"prompt": script}, format="json")
            return result.data["inputs"][result.data["template_id"]]

        missing = fields("Birthday wishes")
        self.assertTrue(missing["photo_label"])
        self.assertIn("recipient", [q["id"] for q in missing["questions"]])
        filled = fields("Happy birthday, Maya! Wishing you joy. No photos.")
        self.assertFalse(filled["photo_label"])
        self.assertEqual(filled["questions"], [])
        self.assertFalse(fields("Safety training")["photo_label"])
        self.assertTrue(fields("Safety training with a photo")["photo_label"])

    def test_all_analyzed_questions_can_be_answered_or_skipped(self):
        result = self.api.post(self.base_url + "/analyze", {}, format="json")
        for index, (slug, details) in enumerate(result.data["inputs"].items()):
            # Split the catalogue sweep into separate rate-limit windows.
            if index and index % 20 == 0:
                cache.clear()
            answers = {q["id"]: "Asha" for q in details["questions"]}
            url = f"{self.base_url}/{slug}/preview"
            for values in (answers, {}):
                preview = self.api.post(url, {"answers": values}, format="json")
                self.assertEqual(preview.status_code, 200, slug)
                self.assertEqual(len(preview.data["scenes"]), 6)
                self.assertIsNone(preview.data["photo"])
                self.assertTrue(all(scene["animation"] for scene in preview.data["scenes"]))
                if "recipient" in values:
                    self.assertIn("Asha", preview.data["scenes"][0]["title"])
                    self.assertNotIn("Maya", preview.data["prompt"])

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_script_match_saves_music_and_animation_on_quote(self):
        result = self.api.post("/api/v2/video-studio/quotes", {
            "kind": "template", "template_id": "auto", "category": "travel",
            "prompt": "Let's take a peaceful beach holiday.",
        }, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["selection"], "Beach Escape / Gentle piano")
        self.assertEqual(Quote.objects.get(pk=result.data["id"]).payload["music"], "gentle")
        self.assertEqual(result.data["aspect_ratio"], "9:16")

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_template_export_formats(self):
        url = "/api/v2/video-studio/quotes"
        data = {"kind": "template", "template_id": "party-surprise", "prompt": "Happy birthday!"}
        for ratio in ("9:16", "16:9", "1:1"):
            result = self.api.post(url, dict(data, aspect_ratio=ratio), format="json")
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(result.data["aspect_ratio"], ratio)
            saved = Quote.objects.get(pk=result.data["id"]).payload
            self.assertTrue(saved["continuous_voiceover"])
            self.assertTrue(all(scene["narration"] for scene in saved["scenes"]))
            self.assertEqual(saved["aspect_ratio"], ratio)
            cards = [scene["picture"] for scene in result.data["scenes"]]
            self.assertEqual(cards, [scene["picture"] for scene in saved["scenes"]])
            self.assertEqual(len(set(cards)), 6)
            self.assertEqual(len({s["design"] for s in saved["scenes"]}), 1)
        count = Quote.objects.count()
        result = self.api.post(url, dict(data, aspect_ratio="3:2"), format="json")
        self.assertEqual(result.status_code, 400)
        self.assertEqual(Quote.objects.count(), count)

    @override_settings(OPENAI_API_KEY="")
    def test_languages_and_birthday_greetings(self):
        from .video_studio_language import speech_request
        for code, label, greeting, model in [
            ("hi", "Hindi", "जन्मदिन मुबारक हो", "eleven_v3"),
            ("ta", "Tamil", "இனிய பிறந்தநாள் வாழ்த்துகள்", "eleven_v3"),
            ("te", "Telugu", "పుట్టినరోజు శుభాకాంక్షలు", "eleven_v3"),
        ]:
            fallback = self.api.post(self.base_url + "/analyze", {
                "category": "birthday", "prompt": "Birthday in " + label}, format="json")
            self.assertEqual(fallback.data["language"], label)
            self.assertEqual(fallback.data["recipient"], "")
            self.assertIn("[name]", fallback.data["script"])
            script = " ".join([greeting + "!"] * 6)
            draft = self.api.post(self.base_url + "/analyze", {"category": "birthday", "prompt": script}, format="json")
            self.assertEqual(draft.data["language"], label)
            result = self.api.post(self.base_url + "/party-surprise/preview", {
                "prompt": script, "answers": {"recipient": "Priya"}}, format="json")
            self.assertIn(greeting, result.data["scenes"][0]["title"])
            self.assertTrue(all(s["narration"] for s in result.data["scenes"]))
            self.assertEqual(speech_request(script, "eleven_multilingual_v2"),
                             {"text": script, "model_id": model, "language_code": code})

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_scene_edits_are_validated_and_persisted_before_submit(self):
        url = "/api/v2/video-studio/quotes"
        edits = [{"title": f"Title {i}", "narration": f"Voice {i}."} for i in range(6)]
        data = {"kind": "template", "template_id": "party-surprise", "scene_edits": edits, "language_code": "fr"}
        result = self.api.post(url, data, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        saved = Quote.objects.get(pk=result.data["id"]).payload
        self.assertEqual(saved["language_code"], "fr")
        self.assertEqual(saved["scenes"][0]["title"], "Title 0")
        self.assertEqual(saved["scenes"][5]["narration"], "Voice 5.")
        self.assertEqual(saved["prompt"], " ".join(s["narration"] for s in edits))
        for bad in (edits[:5], [dict(title="abc", narration="x"*60)]*6, [{}]*6):
            self.assertEqual(self.api.post(url, dict(data, scene_edits=bad), format="json").status_code, 400)
        self.assertFalse(Job.objects.exists())

    def test_language_catalogue_and_routing(self):
        from .video_studio_language import NAMES, speech_request, requested_language
        self.assertEqual(self.api.get("/api/v2/video-studio/plans").data["languages"], NAMES)
        self.assertEqual(len(NAMES), 129)
        for code, name in NAMES.items():
            self.assertEqual(requested_language("Write in " + name), code, name)
            request = speech_request("Test", "eleven_multilingual_v2", code)
            self.assertEqual(request.get("language_code", "en"), code)
        for code in ("ny", "ln", "es", "ja", "ar"):
            self.assertEqual(speech_request("Test", "", code)["model_id"], "eleven_v3")
        for code in ("ace", "bo", "ckb"):
            self.assertEqual(speech_request("Test", "", code)["model_id"], "eleven_v4")
        for bad in ("xx", [], 3):
            self.assertEqual(self.api.post(self.base_url + "/analyze", {
                "category": "birthday", "language_code": bad}, format="json").status_code, 400)

    @override_settings(OPENAI_API_KEY="fake")
    def test_planner_detects_spanish_and_preserves_localized_greeting(self):
        import json
        plan = dict(language_code="es", template_id="birthday-wishes", recipient="Ana", ask=[], photo=False,
                    lines=["¡Felicidades, [name]!", "Hoy es tu día.", "Sonríe.", "Pide un deseo.",
                           "Sopla las velas.", "¡Un abrazo!"],
                    titles=["¡Feliz cumpleaños!", "Tu día", "Sonríe", "Un deseo", "Las velas", "Un abrazo"])
        with patch("studio.video_studio_analysis.requests.post") as post:
            post.return_value.__enter__.return_value.iter_content.return_value = [
                json.dumps({"status": "completed", "output": [{"type": "message", "content": [
                    {"type": "output_text", "text": json.dumps(plan)}]}]}).encode()]
            result = self.api.post(self.base_url + "/analyze", {
                "category": "birthday", "prompt": "Un cumpleaños para Ana"}, format="json").data
        self.assertEqual(result["language_code"], "es")
        preview = self.api.post(self.base_url + "/birthday-wishes/preview", {
            "prompt": result["script"], "answers": {"recipient": "Ana"}, "language_code": "es",
            "titles": result["titles"]}, format="json").data
        self.assertEqual(preview["scenes"][0]["title"], "¡Feliz cumpleaños! · Ana")

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_edit_scene_count_order_and_artwork(self):
        url = "/api/v2/video-studio/quotes"
        data = dict(kind="template", template_id="party-surprise", canvas=True,
                    titles=list("ABCD"), prompt="One.\nTwo.\nThree.\nFour.")
        original = self.api.post(url, data, format="json").data["scenes"]
        rows = list(reversed(original))
        rows.insert(1, dict(title="Added", narration="One more wish.", start_seconds=999))
        result = self.api.post(url, dict(data, scene_edits=rows), format="json")
        self.assertEqual(result.status_code, 200)
        scenes = Quote.objects.get(pk=result.data["id"]).payload["scenes"]
        self.assertEqual(len({s["picture"] for s in scenes}), 5)
        self.assertEqual(scenes[0]["picture"], original[-1]["picture"])
        self.assertEqual(scenes[1]["start_seconds"], scenes[0]["duration_seconds"])
        self.assertEqual(scenes[1]["title"], "Added")
        for count in (3, 13):
            bad = [rows[0]] * count
            self.assertEqual(self.api.post(url, dict(data, scene_edits=bad), format="json").status_code, 400)

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_canvas_lengths_and_review(self):
        url = "/api/v2/video-studio/quotes"
        for count in (1, 3, 4, 5, 8, 12, 13):
            rows = [dict(title=f"Title {i}", narration=f"Voice {i}.") for i in range(count)]
            data = dict(kind="template", template_id="party-surprise", canvas=True,
                        titles=[r["title"] for r in rows], prompt="\n".join(r["narration"] for r in rows))
            result = self.api.post(url, data, format="json")
            if count < 4 or count > 12:
                self.assertEqual(result.status_code, 400)
                continue
            self.assertEqual(result.status_code, 200)
            self.assertLess(len(result.content), 512 * 1024)
            self.assertEqual(len(result.data["scenes"]), count)
            self.assertEqual(len(result.data["artwork"]), count)
            if count == 4:
                initial = result.data["duration_seconds"]
                rows[1]["narration"] = "Today we celebrate the wonderful memories that we have made together over the years."
                for row, scene in zip(rows, result.data["scenes"]):
                    row.update(picture=scene["picture"], position="Middle", colour="Pink")
                review = self.api.post(url, dict(data, scene_edits=rows), format="json")
                self.assertEqual(review.status_code, 200)
                saved = Quote.objects.get(pk=review.data["id"]).payload["scenes"]
                self.assertGreater(review.data["duration_seconds"], initial)
                self.assertLess(saved[0]["duration_seconds"], 5)
                self.assertGreater(saved[1]["duration_seconds"], saved[0]["duration_seconds"])
                self.assertEqual(saved[2]["start_seconds"], sum(s["duration_seconds"] for s in saved[:2]))
                self.assertEqual(review.data["duration_seconds"], sum(s["duration_seconds"] for s in saved))
                for row, scene in zip(rows, saved):
                    self.assertEqual({k: scene[k] for k in row}, row)

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_canvas_photo_and_narration_pace_survive_review(self):
        url = "/api/v2/video-studio/quotes"
        photo = Asset.objects.create(account=self.account, key=f"accounts/{self.account.pk}/image/uploaded/photo",
                                     mime="image/jpeg", size=1200, ready=True)
        data = dict(kind="template", template_id="party-surprise", canvas=True, photo_id=str(photo.pk),
                    titles=["Welcome", "Celebrate", "Wish", "Cheers"],
                    prompt="Happy birthday to you!\nWe wish you a wonderful year.\nMake a wish.\nCheers!",
                    voice_pace="slow")
        result = self.api.post(url, data, format="json")
        self.assertEqual(result.status_code, 200)
        scenes = result.data["scenes"]
        self.assertEqual(scenes[0]["photo_id"], str(photo.pk))
        self.assertNotIn("photo_id", scenes[1])
        scenes[0]["frame"] = dict(mode="fit", rotation=90, zoom=1.25, x=-.2, y=.3)
        review = self.api.post(url, dict(data, scene_edits=scenes), format="json")
        self.assertEqual(review.status_code, 200)
        payload = Quote.objects.get(pk=review.data["id"]).payload
        self.assertEqual(payload["scenes"][0]["frame"], scenes[0]["frame"])
        moved = self.api.post(url, dict(data, scene_edits=scenes[1:] + scenes[:1]), format="json")
        self.assertEqual(moved.status_code, 200)
        self.assertEqual([i for i, row in enumerate(moved.data["scenes"]) if row.get("photo_id")], [3])
        self.assertEqual(moved.data["scenes"][3]["frame"], scenes[0]["frame"])
        self.assertNotIn("frame", payload["scenes"][1])
        scenes[0]["frame"]["zoom"] = 100
        self.assertEqual(self.api.post(url, dict(data, scene_edits=scenes), format="json").status_code, 400)
        self.assertEqual(payload["voice_rate"], .80)
        self.assertEqual(payload["scenes"][0]["photo_id"], str(photo.pk))
        self.assertTrue(payload["scenes"][0]["photo_slot"])
        self.assertEqual(payload["input_key"], photo.key)
        self.assertEqual(self.api.post(url, dict(data, voice_pace=99), format="json").status_code, 400)

    def test_narration_pace_defaults_and_prompt(self):
        from .video_studio_utils import narration_pace
        self.assertEqual(narration_pace("Birthday wishes", "birthday"), "relaxed")
        self.assertEqual(narration_pace("Speak slowly", "travel", "lively"), "slow")
        self.assertEqual(narration_pace("Speak fast", "training"), "fast")
        self.assertEqual(narration_pace("Upbeat party", "celebration"), "lively")

    def test_only_the_listed_test_account_can_preview(self):
        other = APIClient()
        other.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(self.other))
        self.assertEqual(other.get("/api/v2/video-studio/plans").status_code, 404)
        self.assertEqual(other.get("/api/v1/wallet").status_code, 200)
        with override_settings(VIDEO_STUDIO_TESTER_EMAILS=frozenset()):
            self.assertEqual(self.api.get("/api/v2/video-studio/plans").status_code, 404)

    @override_settings(VIDEO_STUDIO_WEB_PREVIEW_ENABLED=False, WEB_ENABLED=True)
    def test_web_preview_stays_off_for_internal_android_testing(self):
        browser = APIClient()
        browser.force_authenticate(user=self.account, token={"web_session": "test-session"})
        self.assertEqual(browser.get("/api/v2/video-studio/plans").status_code, 404)
        with patch("studio.webapp.web_activity.record"):
            self.assertNotContains(browser.get("/app/"), 'id="video-studio-dialog"')
        self.assertEqual(self.api.get("/api/v2/video-studio/plans").status_code, 200)

    def test_preview_uses_defaults_unique_scenes_and_only_designated_photo_slots(self):
        photo = Asset.objects.create(account=self.account, key=f"accounts/{self.account.pk}/image/uploaded/photo",
                                     mime="image/jpeg", size=1200, ready=True)
        response = self.api.post(self.base_url + "/party-surprise/preview", {"photo_id": str(photo.pk)}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["prompt"])
        self.assertEqual(response.data["answers"], {})
        self.assertEqual(response.data["duration_seconds"], 30)
        scenes = response.data["scenes"]
        self.assertEqual(len({scene["id"] for scene in scenes}), 6)
        self.assertEqual([scene["duration_seconds"] for scene in scenes], [4, 5, 5, 6, 5, 5])
        self.assertEqual([scene["start_seconds"] for scene in scenes], [0, 4, 9, 14, 20, 25])
        self.assertEqual([scene["id"] for scene in scenes if scene.get("photo_id")], ["invitation", "finale"])
        self.assertFalse(Quote.objects.exists())
        self.assertFalse(Job.objects.exists())

    def test_preview_keeps_one_voiceover_per_scene(self):
        url = self.base_url + "/party-surprise/preview"
        lines = ["Hello Maya!", "Everyone is here.", "Close your eyes.", "Make a wish.", "Happy birthday!"]
        response = self.api.post(url, {"prompt": "\n".join(lines)}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([scene["narration"] for scene in response.data["scenes"] if scene["narration"]], lines)
        long_sentence = "Dr. Maya wants everybody on the team to read the complete sentence before the next scene starts."
        response = self.api.post(url, {"prompt": long_sentence + " Then take a break."}, format="json")
        scenes = response.data["scenes"]
        self.assertEqual([scene["narration"] for scene in scenes if scene["narration"]], [long_sentence, "Then take a break."])
        self.assertGreater(scenes[0]["duration_seconds"], 4)

    def test_more_sentences_than_slots_are_kept_whole(self):
        url = self.base_url + "/party-surprise/preview"
        lines = ["We are ready.", "Open the door.", "Everyone is here!", "Look at the cake.", "Make a wish.", "Happy birthday!"]
        response = self.api.post(url, {"prompt": " ".join(lines)}, format="json")
        scenes = response.data["scenes"]
        self.assertEqual(len(scenes), 6)
        self.assertEqual(" ".join(scene["narration"] for scene in scenes), " ".join(lines))
        self.assertTrue(all(scene["narration"].endswith((".", "!")) for scene in scenes))

    def test_voice_cuts_follow_timestamps_or_use_text_lengths_without_new_audio(self):
        lines = ["One.", "Two."]
        alignment = {"characters": list("One. Two."), "character_start_times_seconds": [0]*5 + [3]*4}
        self.assertEqual(_voice_cuts(lines, alignment, 10, 8), [0, 58, 192])
        self.assertEqual(_voice_cuts(lines, None, 10, 8), [0, 107, 192])

    def test_continuous_voice_retry_reuses_audio_and_timing(self):
        job = SimpleNamespace(quote=SimpleNamespace(payload={}), provider_context={"voice_cuts": [0, 96]})
        with patch("studio.video_studio_exports._copy_object") as copy, \
                patch("studio.video_studio_exports._audio_key", return_value="saved.wav"), \
                patch("studio.video_studio_exports.requests.post") as request, \
                patch("studio.video_studio_exports._scene_template") as render:
            for stage in ("speech_ready", "assembling"):
                _continuous_template(job, Path("."), stage)
                self.assertEqual(render.call_args.kwargs["cuts"], [0, 96])
            self.assertEqual(copy.call_count, 2)
            request.assert_not_called()

    def test_worker_saves_each_scene_voiceover_before_advancing(self):
        scenes = [{"title": "First", "narration": "Welcome", "duration_seconds": 4},
                  {"title": "Second", "narration": "Let's begin", "duration_seconds": 5}]
        quote = SimpleNamespace(payload={"kind": "video", "scenes": scenes}, provider_cost_paise=3)
        job = SimpleNamespace(pk="job", account_id="account", quote=quote, provider_context={})

        def checkpoint(job, stage, **values):
            job.provider_context.update(values, studio_stage=stage)

        with patch("studio.video_studio_exports._save", side_effect=checkpoint), \
                patch("studio.video_studio_exports._speech") as speak, \
                patch("studio.video_studio_exports.video_studio_voices.choose", side_effect=["warm", "lively"]) as choose_voice:
            self.assertEqual(_scene_template(job, Path("."), None)["state"], "running")
            self.assertEqual(job.provider_context["scenes_done"], 1)
            self.assertEqual(_scene_template(job, Path("."), "scene_speech_ready")["state"], "running")
            self.assertEqual(job.provider_context["scenes_done"], 2)
            self.assertEqual(speak.call_args_list[0].args[1:3], ("Welcome", 4))
            self.assertEqual(speak.call_args_list[1].args[1:3], ("Let's begin", 5))
            self.assertEqual(choose_voice.call_args.kwargs["previous"], "warm")
            self.assertEqual(_scene_template(job, Path("."), "scene_speech_requested")["state"], "failed")
            self.assertEqual(speak.call_count, 2)

    def test_invalid_answers_and_other_users_photos_are_rejected(self):
        photo = Asset.objects.create(account=self.other, key=f"accounts/{self.other.pk}/image/uploaded/photo",
                                     mime="image/jpeg", size=1200, ready=True)
        url = self.base_url + "/party-surprise/preview"
        self.assertEqual(self.api.post(url, {"photo_id": str(photo.pk)}, format="json").status_code, 404)
        self.assertEqual(self.api.post(url, {"answers": {"unknown": "value"}}, format="json").status_code, 400)
        self.assertEqual(self.api.post(url, {"answers": {"recipient": ["Maya"]}}, format="json").status_code, 400)

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TRIAL_ENABLED=True,
                       VIDEO_STUDIO_TEMPLATE_COST=4, VIDEO_STUDIO_AVATAR_COST=30, VIDEO_STUDIO_SONG_COST=1,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="", FAL_KEY="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400, MAX_ACTIVE_JOBS=3)
    def test_export_quote_uses_private_job_route_and_reserves_free_slots_once(self):
        base = "/api/v2/video-studio"
        quote = self.api.post(base + "/quotes", {
            "kind": "template", "template_id": "party-surprise", "sample": True, "trial": True,
        }, format="json")
        self.assertEqual(quote.status_code, 200, quote.data)
        self.assertEqual((quote.data["credits"], quote.data["duration_seconds"]), (0, 30))
        self.assertEqual(len(quote.data["scenes"]), 6)
        self.assertLessEqual(sum(len(scene["narration"]) for scene in quote.data["scenes"]), 330)
        payload = {"quote_id": quote.data["id"]}
        key = "studio-template-test-123"
        self.assertEqual(self.api.post("/api/v1/jobs", payload, format="json", HTTP_IDEMPOTENCY_KEY=key).status_code, 404)
        first = self.api.post(base + "/jobs", payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
        repeat = self.api.post(base + "/jobs", payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual((first.status_code, repeat.status_code), (202, 200))
        self.assertEqual(first.data["id"], repeat.data["id"])
        self.assertEqual(first.data["duration"], 30)
        original = quote.data["scenes"]
        self.assertEqual(original[0]["title"], "Happy birthday, Maya!")
        again = self.api.post(base + "/quotes", {
            "kind": "template", "template_id": "party-surprise", "sample": True, "trial": True,
        }, format="json")
        self.assertEqual(again.status_code, 200, again.data)
        next_scenes = again.data["scenes"]
        self.assertNotEqual(original[0]["design"], next_scenes[0]["design"])
        self.assertEqual(len({s["picture"] for s in original + next_scenes}), 12)
        self.assertEqual(Quote.objects.get(pk=payload["quote_id"]).payload["scenes"], original)
        plans = self.api.get(base + "/plans").data
        self.assertEqual(plans["free_allowances"][0]["remaining"], 5)
        # A draft opened on another device can have the same initial selection.
        stale = Quote.objects.get(pk=again.data["id"])
        stale.payload["scenes"] = original
        stale.save(update_fields=["payload"])
        second = self.api.post(base + "/jobs", {"quote_id": str(stale.pk)}, format="json",
                               HTTP_IDEMPOTENCY_KEY="other-device-job")
        self.assertEqual(second.status_code, 202, second.data)
        stale.refresh_from_db()
        fresh = stale.payload["scenes"]
        self.assertNotEqual(original[0]["design"], fresh[0]["design"])
        self.assertEqual(len({s["picture"] for s in original + fresh}), 12)
        self.assertFalse(Rate.objects.get(pk="studio-export-template").enabled)

    @override_settings(VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_AVATAR_COST=30, VIDEO_STUDIO_SONG_COST=1,
                       ELEVENLABS_API_KEY="test", ELEVENLABS_VOICE_ID="voice123", FAL_KEY="test",
                       S3_BUCKET="test-bucket", DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_avatar_requires_consent_and_photo_ownership_song_has_fixed_duration(self):
        url = "/api/v2/video-studio/quotes"
        photo = Asset.objects.create(account=self.other, key=f"accounts/{self.other.pk}/image/uploaded/photo",
                                     mime="image/jpeg", size=1200, ready=True)
        request = {"kind": "avatar", "prompt": "Welcome to the show", "photo_id": str(photo.pk)}
        self.assertEqual(self.api.post(url, request, format="json").status_code, 400)
        self.assertEqual(self.api.post(url, {**request, "consent": True}, format="json").status_code, 404)
        song = self.api.post(url, {"kind": "song", "prompt": "upbeat jazz", "duration_seconds": 120}, format="json")
        self.assertEqual(song.status_code, 200, song.data)
        self.assertEqual(song.data["duration_seconds"], 15)
        self.assertGreater(song.data["credits"], 0)

    @override_settings(ELEVENLABS_VOICE_ID="fallback")
    def test_voice_matches_prompt_tone_and_prefers_matching_language(self):
        with patch("studio.video_studio_voices._catalogue", return_value=[
            {"id": "training", "gender": "female", "languages": ["en"], "words": ["formal"]},
            {"id": "festive", "gender": "male", "languages": ["en"], "words": ["upbeat"]},
            {"id": "hindi", "gender": "female", "languages": ["hi"], "words": ["warm"]},
        ]):
            self.assertEqual(choose("Welcome to the company", "corporate"), "training")
            self.assertEqual(choose("Happy birthday!"), "festive")
            self.assertEqual(choose("नमस्ते"), "hindi")
        with patch("studio.video_studio_voices._catalogue", return_value=[]):
            self.assertEqual(choose("Welcome"), "fallback")

    def test_plans_keep_the_approved_duration_comparison_and_checkout_disabled(self):
        response = self.api.get("/api/v2/video-studio/plans")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["checkout_enabled"])
        self.assertEqual([plan["image_story_max_seconds"] for plan in response.data["plans"]], [30, 45, 160, 190, 300])
        self.assertEqual([plan["motion_max_seconds"] for plan in response.data["plans"]], [15, 45, 60, 120, 180])
        self.assertEqual([item["included"] for item in response.data["free_allowances"]], [6, 15, 15, 1])
        self.assertFalse(any(item["available"] for item in response.data["free_allowances"]))

    @override_settings(VIDEO_STUDIO_TRIAL_ENABLED=True, DAILY_PROVIDER_BUDGET_PAISE=6400, MAX_ACTIVE_JOBS=3)
    def test_trial_quotes_are_cost_capped_and_submissions_share_one_allowance(self):
        rate = Rate.objects.create(
            slug="pixverse-v6-360p-silent", title="Internal title", kind="video",
            provider_model="fal:pixverse-v6", enabled=True, unit_cost_paise=3, max_units=15,
            config={"durations": [5, 10, 15], "generated_audio": False, "input_modes": ["text"]},
        )
        with patch("studio.services.enabled_rates", side_effect=lambda: Rate.objects.filter(enabled=True)):
            url = "/api/v2/video-studio/trial/quotes"
            jobs = "/api/v2/video-studio/trial/jobs"
            data = {"kind": "motion_seconds", "duration_seconds": 15, "prompt": "Clouds over a lake"}
            first = self.api.post(url, data, format="json")
            second = self.api.post(url, data, format="json")
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 200)
            self.assertEqual(first.data["credits"], 0)
            self.assertNotContains(first, "pixverse", status_code=200)
            rejected = self.api.post("/api/v1/jobs", {"quote_id": first.data["id"]}, format="json",
                                     HTTP_IDEMPOTENCY_KEY="blocked-v1-trial")
            self.assertEqual(rejected.status_code, 404)
            created = self.api.post(jobs, {"quote_id": first.data["id"]}, format="json",
                                    HTTP_IDEMPOTENCY_KEY="first-trial")
            self.assertEqual(created.status_code, 202)
            replay = self.api.post(jobs, {"quote_id": first.data["id"]}, format="json",
                                   HTTP_IDEMPOTENCY_KEY="first-trial")
            self.assertEqual(replay.status_code, 200)
            self.assertEqual(replay.data["id"], created.data["id"])
            blocked = self.api.post(jobs, {"quote_id": second.data["id"]}, format="json",
                                    HTTP_IDEMPOTENCY_KEY="second-trial")
            self.assertEqual(blocked.status_code, 402)
            self.assertEqual(Job.objects.count(), 1)
            from .services import cancel_job
            cancel_job(self.account, created.data["id"])
            rate.unit_cost_paise = 4
            rate.save(update_fields=["unit_cost_paise"])
            self.assertEqual(self.api.post(url, data, format="json").status_code, 409)

    def test_trial_quotes_disabled_separately(self):
        response = self.api.post("/api/v2/video-studio/trial/quotes",
                                 {"kind": "images", "prompt": "Landscape"}, format="json")
        self.assertEqual(response.status_code, 409)

    @override_settings(VIDEO_STUDIO_TRIAL_ENABLED=True, DAILY_PROVIDER_BUDGET_PAISE=6400)
    def test_trial_job_uses_provider_budget_without_debiting_the_wallet(self):
        from .models import Budget, Wallet
        from .services import finish_job

        Rate.objects.create(slug="z-image-turbo-1k", title="Private label", kind="image",
                            provider_model="fal:z-image-turbo", enabled=True, unit_cost_paise=1, max_units=1)
        with patch("studio.services.enabled_rates", side_effect=lambda: Rate.objects.filter(enabled=True)):
            quote = self.api.post("/api/v2/video-studio/trial/quotes",
                                  {"kind": "images", "prompt": "Landscape"}, format="json")
            self.assertEqual(quote.status_code, 200)
            response = self.api.post("/api/v2/video-studio/trial/jobs", {"quote_id": quote.data["id"]},
                                     format="json", HTTP_IDEMPOTENCY_KEY="image-trial-job")
            self.assertEqual(response.status_code, 202)
            job = Job.objects.get(pk=response.data["id"])
            self.assertEqual(Budget.objects.get(pk=job.budget_id).reserved_paise, 1)
            output = Asset.objects.create(account=self.account, key=f"accounts/{self.account.pk}/image/generated/example",
                                          mime="image/jpeg", size=1200, ready=True)
            finish_job(job.pk, "succeeded", actual_cost=1, asset=output)
            finish_job(job.pk, "succeeded", actual_cost=1, asset=output)
            budget = Budget.objects.get(pk=job.budget_id)
            self.assertEqual((budget.reserved_paise, budget.spent_paise), (0, 1))
            wallet = Wallet.objects.get(account=self.account)
            self.assertEqual((wallet.balance_paise, wallet.held_paise), (0, 0))
            response = self.api.get("/api/v2/video-studio/plans")
            self.assertEqual(next(row for row in response.data["free_allowances"] if row["id"] == "images")["remaining"], 14)
