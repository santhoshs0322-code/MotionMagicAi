from django.test import SimpleTestCase

from .video_studio_api import TEMPLATES
from .video_studio_utils import prepare_template_preview


class StockTests(SimpleTestCase):
    def test_all_categories_and_templates(self):
        groups = set()
        for slug, template in TEMPLATES.items():
            category = template["category"]
            groups.add(category)
            prompt = "Scene one. My own words. Heading three. More detail. Nearly done. My ending."
            rows = prepare_template_preview(None, slug, template, {"prompt": prompt})["scenes"]
            self.assertEqual(rows[1]["title"], "My own words")
            self.assertEqual(rows[-1]["title"], "My ending")
            self.assertEqual(len({row["id"] for row in rows}), 6)
        self.assertEqual(groups, {"birthday", "celebration", "travel", "training", "corporate", "social", "other"})

    def test_destination_overrides_default_script(self):
        slug = "weekend-in-jaipur"
        result = prepare_template_preview(None, slug, TEMPLATES[slug], {"answers": {"destination": "Kerala"}})
        self.assertEqual(result["scenes"][0]["title"], "Kerala")
        self.assertNotIn("Jaipur", result["prompt"])
        self.assertNotIn("Jaipur", " ".join(row["title"] for row in result["scenes"]))
