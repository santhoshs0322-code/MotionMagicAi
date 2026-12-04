from xml.etree import ElementTree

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
        self.assertEqual([row.text for row in urls],["https://motionmagicai.in/","https://motionmagicai.in/app/pricing/"])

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
            self.assertEqual(self.get("/robots.txt").content,b"User-agent: *\nDisallow: /\n")
            self.assertEqual(len(ElementTree.fromstring(self.get("/sitemap.xml").content)),0)
