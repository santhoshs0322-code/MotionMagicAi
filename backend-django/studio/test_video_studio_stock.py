from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from .video_studio_api import TEMPLATES
from .video_studio_stock import StockFootage, keywords, safe_url
from .video_studio_utils import prepare_template_preview


@override_settings(PEXELS_API_KEY="test-key")
class StockTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.scene = {"title": "Kerala with Asha", "narration": "Call 9876543210", "layout_index": 0,
                      "template_id": "beach-escape"}

    def test_all_categories_and_templates(self):
        groups = set()
        for slug, template in TEMPLATES.items():
            category = template["category"]
            groups.add(category)
            prompt = "Scene one. My own words. Heading three. More detail. Nearly done. My ending."
            rows = prepare_template_preview(None, slug, template, {"prompt": prompt})["scenes"]
            self.assertEqual(rows[1]["title"], "My own words")
            self.assertEqual(rows[-1]["title"], "My ending")
            self.assertEqual(len({keywords(category, row) for row in rows}), 6)
        self.assertEqual(len(groups), 6)

    def test_destination_overrides_default_script(self):
        slug = "weekend-in-jaipur"
        result = prepare_template_preview(None, slug, TEMPLATES[slug], {"answers": {"destination": "Kerala"}})
        self.assertEqual(result["scenes"][0]["title"], "Kerala")
        self.assertNotIn("Jaipur", result["prompt"])
        self.assertNotIn("Jaipur", " ".join(row["title"] for row in result["scenes"]))

    def test_urls_and_privacy(self):
        self.assertEqual(keywords("travel", self.scene), "kerala aerial beach")
        for url in ("file:///tmp/video.mp4", "https://videos.pexels.com.fake/video-files/1.mp4",
                    "https://videos.pexels.com@other.example/video-files/1.mp4", "https://["):
            self.assertFalse(safe_url(url))

    @override_settings(PEXELS_API_KEY="")
    @patch("studio.video_studio_stock.requests.get")
    def test_disabled(self, get):
        self.assertIsNone(StockFootage("travel", "1:1").fetch(self.scene, Path(".")))
        get.assert_not_called()

    @patch("studio.video_studio_stock.requests.get", side_effect=requests.Timeout)
    def test_timeout_stops_further_searches(self, get):
        stock = StockFootage("travel", "16:9")
        for _ in range(2):
            self.assertIsNone(stock.fetch(self.scene, Path(".")))
        get.assert_called_once()

    @patch("studio.video_studio_stock.requests.get")
    def test_result_cache_no_repeat_no_key_on_download(self, get):
        search, download = MagicMock(), MagicMock()
        get.side_effect = [search, download]
        search.__enter__.return_value.status_code = 200
        download.__enter__.return_value.status_code = 200
        download.__enter__.return_value.headers = {"Content-Type": "video/mp4"}
        download.__enter__.return_value.iter_content.return_value = [b"0000ftypisom"]
        item = dict(file_type="video/mp4", link="https://videos.pexels.com/video-files/1.mp4",
                    width=720, height=1280)
        with TemporaryDirectory() as directory, patch("studio.video_studio_stock.read_json", return_value={
                "videos": [dict(id=1, duration=10, video_files=[item])]}):
            stock = StockFootage("travel", "9:16")
            self.assertTrue(stock.fetch(self.scene, Path(directory)).is_file())
            self.assertIsNone(stock.fetch(self.scene, Path(directory)))
        self.assertEqual(get.call_count, 2)
        self.assertNotIn("headers", get.call_args_list[-1].kwargs)
