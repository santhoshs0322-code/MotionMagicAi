from xml.etree import ElementTree
from unittest.mock import patch

from django.test import TestCase, override_settings


@override_settings(WEB_ENABLED=True, WEB_TEST_GATE_ENABLED=False,
    WEB_PUBLIC_URL="https://motionmagicai.in", ALLOWED_HOSTS=["motionmagicai.in","api.motionmagicai.in","testserver"])
class SearchIndexingTests(TestCase):
    def get(self,path,host="motionmagicai.in"):
        return self.client.get(path,HTTP_HOST=host)

    def test_robots_and_sitemap_only_advertise_public_pages(self):
        response = self.get("/robots.txt")
        self.assertEqual(response.status_code,200)
        self.assertIn("text/plain",response["Content-Type"])
        self.assertContains(response,"Disallow: /owner/")
        self.assertContains(response,"Disallow: /app/")
        self.assertContains(response,"Allow: /app/assets/")
        self.assertContains(response,"Allow: /app/pricing/$")
        self.assertContains(response,"Sitemap: https://motionmagicai.in/sitemap.xml")
        response = self.get("/sitemap.xml")
        self.assertEqual(response.status_code,200)
        urls = ElementTree.fromstring(response.content).findall("{*}url/{*}loc")
        self.assertEqual([row.text for row in urls], [
            "https://motionmagicai.in/", "https://motionmagicai.in/app/pricing/",
            "https://motionmagicai.in/discover/",
            "https://motionmagicai.in/photo-tools/", "https://motionmagicai.in/image-to-video/",
            "https://motionmagicai.in/text-to-video/", "https://motionmagicai.in/long-story/",
        ])

    def test_feature_pages_have_distinct_canonicals_and_store_links(self):
        features = {
            "/photo-tools/": ("Give your photos a second look.", "?page=photo-tools"),
            "/image-to-video/": ("One photo. A whole new moment.", "?page=create&amp;mode=photo"),
            "/text-to-video/": ("Describe it. Watch it move.", "?page=create&amp;mode=text"),
            "/long-story/": ("One idea. A whole story.", "?page=create&amp;mode=long"),
        }
        for path, (heading, destination) in features.items():
            with self.subTest(path=path):
                response = self.get(path)
                self.assertContains(response, f'<link rel="canonical" href="https://motionmagicai.in{path}">', count=1)
                self.assertContains(response, heading)
                self.assertContains(response, 'href="https://play.google.com/store/apps/details?id=com.gamixtv.MotionMagicAI"')
                self.assertContains(response, f'href="/app/{destination}"')
                self.assertNotIn("noindex", response.get("X-Robots-Tag", ""))
                self.assertEqual(self.get(path, "api.motionmagicai.in")["X-Robots-Tag"], "noindex, nofollow")

    def test_landing_views_and_validated_clicks(self):
        with patch("studio.webapp.web_activity.record") as record, patch("studio.webapp.authentication.rate_limit"):
            self.get("/photo-tools/")
            self.assertEqual(record.call_args.args[1], "landing_view")
            self.assertEqual(record.call_args.kwargs["page"], "photo-tools")
            record.reset_mock()
            self.client.head("/photo-tools/", HTTP_HOST="motionmagicai.in")
            self.client.get("/photo-tools/", HTTP_HOST="motionmagicai.in", HTTP_SEC_PURPOSE="prefetch")
            record.assert_not_called()

            url = "/app/landing-activity/"
            payload = {"page": "photo-tools", "action": "landing_android"}
            response = self.client.post(url, payload, content_type="application/json", HTTP_HOST="motionmagicai.in")
            self.assertEqual(response.status_code, 204)
            self.assertEqual(record.call_args.args[1], "landing_android")
            beacon = self.client.post(url, "page=photo-tools&action=landing_android",
                                      content_type="application/x-www-form-urlencoded", HTTP_HOST="motionmagicai.in")
            self.assertEqual(beacon.status_code, 204)
            self.assertEqual(record.call_args.args[1], "landing_android")
            record.reset_mock()
            for invalid in ({"page": "/owner/", "action": "landing_android"},
                            {"page": "photo-tools", "action": "landing_view"},
                            {"page": "photo-tools", "action": "landing_navigation", "target": "https://example.com"}):
                response = self.client.post(url, invalid, content_type="application/json", HTTP_HOST="motionmagicai.in")
                self.assertEqual(response.status_code, 400)
            record.assert_not_called()

    def test_discover_is_public_and_uses_same_origin_media(self):
        response = self.get("/discover/")
        self.assertContains(response, '<link rel="canonical" href="https://motionmagicai.in/discover/">')
        self.assertContains(response, "Photo Tools")
        self.assertContains(response, "Image to Video")
        self.assertContains(response, 'href="/app/"')
        self.assertNotIn("noindex", response.get("X-Robots-Tag", ""))
        files = response.context["files"]
        css = self.get(files["discover_css"])
        self.addCleanup(css.close)
        self.assertEqual(css.status_code, 200)
        self.assertIn("text/css", css["Content-Type"])
        video = self.client.get(files["home_banner_mp4"], HTTP_HOST="motionmagicai.in", HTTP_RANGE="bytes=0-31")
        self.addCleanup(video.close)
        self.assertEqual(video.status_code, 206)
        self.assertIn("video/mp4", video["Content-Type"])
        self.assertEqual(len(b"".join(video.streaming_content)), 32)
        self.assertContains(self.get("/"), 'href="/discover/"')

    def test_home_has_server_rendered_content_and_single_canonical(self):
        response = self.get("/")
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'<link rel="canonical" href="https://motionmagicai.in/">',count=1)
        self.assertContains(response,'<meta name="robots" content="index, follow">')
        self.assertContains(response,"Create AI images, videos and stories with MotionMagic AI")
        self.assertContains(response,'<title>MotionMagic AI | AI Image &amp; Video Generator</title>',count=1)
        self.assertNotIn("noindex",response.get("X-Robots-Tag",""))
        response = self.get("/app/pricing/")
        self.assertContains(response,'<link rel="canonical" href="https://motionmagicai.in/app/pricing/">')
        self.assertNotIn("noindex",response.get("X-Robots-Tag",""))

    def test_private_pages_and_duplicate_app_entry_are_not_indexable(self):
        for path in ("/app/","/app/payments/","/api/v1/jobs","/auth/motion-ai/config"):
            response = self.get(path)
            self.assertIn("noindex",response["X-Robots-Tag"],path)
        self.assertContains(self.get("/app/"),'<link rel="canonical" href="https://motionmagicai.in/">')

    def test_api_host_and_testing_gate_never_advertise_indexable_pages(self):
        self.assertEqual(self.get("/robots.txt","api.motionmagicai.in").content,b"User-agent: *\nDisallow: /\n")
        self.assertEqual(len(ElementTree.fromstring(self.get("/sitemap.xml","api.motionmagicai.in").content)),0)
        with override_settings(WEB_TEST_GATE_ENABLED=True,WEB_TEST_USERNAME="tester",WEB_TEST_PASSWORD="test-password-long-enough"):
            self.assertEqual(self.get("/discover/").status_code, 401)
            self.assertEqual(self.get("/photo-tools/").status_code, 401)
            self.assertEqual(self.get("/robots.txt").content,b"User-agent: *\nDisallow: /\n")
            self.assertEqual(len(ElementTree.fromstring(self.get("/sitemap.xml").content)),0)
