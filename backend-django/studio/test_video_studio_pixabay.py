"""Tests for the opt-in user search and export handoff."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, MagicMock

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .authentication import issue_token
from .errors import Problem
from .models import Account, Quote
from .video_studio_pixabay import resolve
from .video_studio_stock import StockFootage


@override_settings(PIXABAY_API_KEY="fake-key", VIDEO_STUDIO_ENABLED=True,
                   VIDEO_STUDIO_TESTER_EMAILS=frozenset({"editor@example.test"}),
                   VIDEO_STUDIO_EXPORTS_ENABLED=True, VIDEO_STUDIO_TEMPLATE_COST=4,
                   ELEVENLABS_API_KEY="fake", ELEVENLABS_VOICE_ID="test", S3_BUCKET="test",
                   DAILY_PROVIDER_BUDGET_PAISE=6400)
class PixabaySearchTests(TestCase):
    base = "/api/v2/video-studio"
    search = base + "/stock/search"
    clip = "https://cdn.pixabay.com/video/2026/01/01/17-1234_medium.mp4"

    def setUp(self):
        cache.clear()
        self.account = Account.objects.create(google_sub="editor", email="editor@example.test")
        self.api = APIClient()
        self.api.credentials(HTTP_X_MOTION_FLOW="studio-monthly-v1", HTTP_AUTHORIZATION="Bearer " + issue_token(self.account))

    def post(self, query="Garden brunch"):
        return self.api.post(self.search, {"query": query}, format="json")

    def mock_result(self, get, url=None):
        response = get.return_value.__enter__.return_value
        response.status_code = 200
        hit = {"id": 17, "duration": 12, "user": "Artist", "videos": {
            "medium": {"url": url or self.clip, "size": 2000000, "width": 1280, "height": 720},
            "tiny": {"thumbnail": self.clip.replace("medium.mp4", "tiny.jpg"), "width": 480, "height": 270}}}
        response.iter_content.return_value = [json.dumps({"hits": [hit]}).encode()]

    @patch("studio.video_studio_pixabay.requests.get")
    def test_scene_selection_and_cache(self, get):
        self.mock_result(get)
        self.assertTrue(self.api.get(self.base + "/templates").data["pixabay"])
        self.assertEqual(self.post("").status_code, 400)
        self.assertEqual(APIClient().post(self.search, {}, format="json").status_code, 401)
        get.assert_not_called()
        first = self.post()
        self.assertEqual(first.status_code, 200, first.data)
        row = first.data["results"][0]
        self.assertNotIn("url", row)
        self.assertNotIn("fake-key", str(first.data))
        self.assertEqual(self.post(" garden   BRUNCH ").status_code, 200)
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs["params"]["safesearch"], "true")
        token = row["token"]
        other = Account.objects.create(google_sub="other", email="other@example.test")
        for owner, values in [(other, [token]), (self.account, [token, token]), (self.account, [self.clip])]:
            with self.assertRaises(Problem):
                resolve(owner, values)
        quote = self.api.post(self.base + "/quotes", {"kind": "template", "template_id": "garden-brunch",
                                                      "stock_tokens": [token]}, format="json")
        self.assertEqual(quote.status_code, 200, quote.data)
        self.assertNotIn(self.clip, str(quote.data))
        self.assertEqual(Quote.objects.get().payload["stock_clips"], [self.clip])
        data = dict(kind="template", template_id="garden-brunch", canvas=True, stock_tokens=[token])
        scenes = self.api.post(self.base + "/quotes", data, format="json").data["scenes"]
        self.assertEqual(scenes[0]["stock_index"], 0)
        data["scene_edits"] = scenes[1:] + scenes[:1]
        moved = self.api.post(self.base + "/quotes", data, format="json")
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(moved.data["scenes"][-1]["stock_index"], 0)
        self.assertEqual(moved.data["scenes"][0]["stock_index"], -1)
        data["scene_edits"][0]["stock_index"] = -2
        self.assertEqual(self.api.post(self.base + "/quotes", data, format="json").status_code, 400)
        cache.clear()
        with self.assertRaises(Problem):
            resolve(self.account, [token])

    @override_settings(PIXABAY_API_KEY="")
    @patch("studio.video_studio_pixabay.requests.get")
    def test_disabled(self, get):
        self.assertFalse(self.api.get(self.base + "/templates").data["pixabay"])
        self.assertEqual(self.post().status_code, 404)
        get.assert_not_called()

    @patch("studio.video_studio_pixabay.requests.get")
    def test_untrusted_and_unavailable(self, get):
        self.mock_result(get, "https://cdn.pixabay.com.invalid/video/a.mp4")
        self.assertEqual(self.post().data["results"], [])
        get.return_value.__enter__.return_value.status_code = 429
        self.assertEqual(self.post("flowers").status_code, 503)

    @patch("studio.video_studio_stock.requests.get")
    def test_worker_downloads_selected_clip_without_provider_search(self, get):
        response = get.return_value.__enter__.return_value
        response.status_code = 200
        response.headers = {"Content-Type": "video/mp4"}
        response.iter_content.return_value = [b"0000ftypisom"]
        stock = StockFootage()
        with TemporaryDirectory() as directory:
            scene = {"layout_index": 0}
            self.assertIsNone(stock.fetch(scene, Path(directory), "file:///tmp/input.mp4"))
            self.assertTrue(stock.fetch(scene, Path(directory), self.clip).is_file())
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], self.clip)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertNotIn("headers", get.call_args.kwargs)
