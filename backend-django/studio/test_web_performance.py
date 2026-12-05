import base64
import hashlib
import re

from django.conf import settings
from django.test import TestCase, override_settings

from .webapp import version


@override_settings(WEB_ENABLED=True,WEB_TEST_GATE_ENABLED=False,WEB_PUBLIC_URL="https://motionmagicai.in")
class WebPerformanceTests(TestCase):
    def test_first_visit_has_visible_main_and_responsive_hero_before_javascript(self):
        response = self.client.get("/")
        self.assertContains(response,'<main id="login" class="login">')
        self.assertContains(response,'id="startup" class="startup hidden"')
        self.assertContains(response,'<video id="login-intro"')
        self.assertContains(response,'preload="none"')
        self.assertContains(response,'muted loop playsinline')

    def test_saved_session_keeps_initial_loading_screen(self):
        self.client.cookies[settings.WEB_SESSION_COOKIE] = "saved-session-for-test"
        response = self.client.get("/")
        self.assertContains(response,'<main id="login" class="login hidden">')
        self.assertContains(response,'id="startup" class="startup"')

    def test_inline_theme_has_matching_csp_hash_and_fonts_are_preloaded(self):
        for path in ("/","/app/pricing/"):
            response = self.client.get(path)
            script = re.search(r"<script>(.*?)</script>",response.content.decode(),re.S).group(1)
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            policy = response["Content-Security-Policy"]
            self.assertIn("'sha256-"+digest+"'",policy)
            script_policy = next(part for part in policy.split(";") if part.strip().startswith("script-src "))
            self.assertNotIn("unsafe-inline",script_policy)
            self.assertNotContains(response,'<script src="/app/assets/'+version('theme.js')+'/theme.js">')
            for name in ("font-regular.woff2","font-bold.woff2"):
                url = "/app/assets/"+version(name)+"/"+name
                self.assertContains(response,'rel="preload" href="'+url+'" as="font"')
                font = self.client.get(url)
                self.assertEqual(font.status_code,200)
                self.assertIn("immutable",font["Cache-Control"])
                font.close()
