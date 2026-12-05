from django.test import TestCase

from .webapp import STATIC, version


class IntroMediaTests(TestCase):
    def url(self):
        return '/app/assets/'+version('studio-intro.mp4')+'/studio-intro.mp4'

    def test_intro_streams_a_bounded_byte_range(self):
        response=self.client.get(self.url(),HTTP_RANGE='bytes=0-31')
        self.assertEqual(response.status_code,206)
        self.assertEqual(response['Content-Length'],'32')
        self.assertEqual(response['Content-Type'],'video/mp4')
        self.assertEqual(response['Accept-Ranges'],'bytes')
        self.assertEqual(b''.join(response.streaming_content),(STATIC/'studio-intro.mp4').read_bytes()[:32])
        response.close()

    def test_suffix_invalid_range_and_cache_validation(self):
        response=self.client.get(self.url(),HTTP_RANGE='bytes=-16')
        self.assertEqual(response.status_code,206)
        self.assertEqual(b''.join(response.streaming_content),(STATIC/'studio-intro.mp4').read_bytes()[-16:])
        etag=response['ETag'];response.close()
        self.assertEqual(self.client.get(self.url(),HTTP_RANGE='bytes=999999999-').status_code,416)
        self.assertEqual(self.client.get(self.url(),HTTP_RANGE='bytes=0-1,5-10').status_code,416)
        self.assertEqual(self.client.get(self.url(),HTTP_IF_NONE_MATCH=etag).status_code,304)
        response=self.client.get(self.url(),HTTP_RANGE='bytes=0-31',HTTP_IF_RANGE='"outdated"')
        self.assertEqual(response.status_code,200)
        response.close()
