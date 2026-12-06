from django.test import TestCase, override_settings

from .webapp import STATIC, version


@override_settings(WEB_ENABLED=True, WEB_TEST_GATE_ENABLED=False)
class HomeBannerTests(TestCase):
    def test_home_has_deferred_video_and_existing_create_action(self):
        response = self.client.get('/')
        self.assertContains(response, 'id="home-banner-video"')
        self.assertContains(response, 'files.home_banner_mp4', count=0)
        self.assertNotContains(response, 'id="home-banner-toggle"')
        self.assertContains(response, 'Start creating')
        self.assertContains(response, 'preload="none"')

    def test_home_video_supports_cached_byte_range_streaming(self):
        url = '/app/assets/'+version('home-banner.mp4')+'/home-banner.mp4'
        response = self.client.get(url, HTTP_RANGE='bytes=0-31')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response['Content-Length'], '32')
        self.assertIn('immutable', response['Cache-Control'])
        self.assertEqual(b''.join(response.streaming_content), (STATIC/'home-banner.mp4').read_bytes()[:32])
        response.close()

    def test_first_output_clip_stays_on_signin_and_is_removed_from_pricing(self):
        url = '/app/assets/'+version('showcase-video.mp4')+'/showcase-video.mp4'
        response = self.client.get('/')
        self.assertContains(response, url)
        self.assertContains(response, 'id="login-intro"')
        self.assertNotContains(response, 'class="creation-preview-video"')
        response = self.client.get('/app/pricing/')
        self.assertNotContains(response, url)
        self.assertNotContains(response, 'class="creation-preview-video"')
        response = self.client.get(url, HTTP_RANGE='bytes=0-31')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(len(b''.join(response.streaming_content)), 32)
        response.close()
