import base64
import hashlib
import io
import re

from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings

from .experience import context, language, web_catalog
from .localization import messages


@override_settings(WEB_ENABLED=True, WEB_TEST_GATE_ENABLED=False)
class ExperienceTests(TestCase):
    def setUp(self): self.factory = RequestFactory()

    @override_settings(TRUST_EDGE_COUNTRY=False)
    def test_untrusted_country_headers_do_not_change_currency(self):
        request = self.factory.get('/', HTTP_CF_IPCOUNTRY='US', HTTP_X_MOTION_COUNTRY='US')
        self.assertEqual(context(request)['currency'], 'INR')

    @override_settings(TRUST_EDGE_COUNTRY=True)
    def test_only_sanitized_header_from_private_proxy_is_accepted(self):
        raw = self.factory.get('/', HTTP_CF_IPCOUNTRY='US')
        self.assertEqual(context(raw)['currency'], 'INR')
        trusted = self.factory.get('/', HTTP_X_MOTION_COUNTRY='US', REMOTE_ADDR='172.18.0.4')
        self.assertEqual(context(trusted)['currency'], 'USD')
        untrusted = self.factory.get('/', HTTP_X_MOTION_COUNTRY='US', REMOTE_ADDR='8.8.8.8')
        self.assertEqual(context(untrusted)['currency'], 'INR')

    @override_settings(TRUST_EDGE_COUNTRY=True)
    def test_language_preference_beats_country_and_country_never_changes_manual_choice(self):
        request = self.factory.get('/', HTTP_X_MOTION_COUNTRY='IN', HTTP_ACCEPT_LANGUAGE='ta-IN,hi;q=0.8')
        self.assertEqual(language(request), 'ta')
        request.COOKIES['motion_language'] = 'te'
        self.assertEqual(language(request), 'te')
        fallback = self.factory.get('/', HTTP_X_MOTION_COUNTRY='IN', HTTP_ACCEPT_LANGUAGE='fr')
        self.assertEqual(language(fallback), 'hi')

    @override_settings(TRUST_EDGE_COUNTRY=True, PAYU_ENABLED=True, WEB_USD_PACK_PRICES={200:199})
    def test_foreign_prices_are_never_charged_while_merchant_activation_is_pending(self):
        request = self.factory.get('/', HTTP_X_MOTION_COUNTRY='US')
        info, packs = web_catalog(request)
        self.assertEqual(info['currency'], 'USD')
        self.assertEqual(next(p for p in packs if p['credits']==200)['amount_paise'],199)
        self.assertFalse(any(p['available'] for p in packs))

    def test_four_language_catalogues_have_matching_keys_and_no_empty_values(self):
        catalog = messages()
        self.assertEqual(set(catalog), {'en','hi','ta','te'})
        for code, values in catalog.items():
            self.assertEqual(set(values), set(catalog['en']))
            self.assertTrue(all(values.values()))

    def test_tamil_first_paint_preserves_inline_script_csp_and_prompt_markup(self):
        self.client.cookies['motion_language'] = 'ta'
        response = self.client.get('/')
        self.assertContains(response, 'lang="ta"')
        self.assertContains(response, messages()['ta']['Welcome to your studio'])
        script = re.search(r'<script>(.*?)</script>', response.content.decode(), re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn("'sha256-"+digest+"'", response['Content-Security-Policy'])
        self.assertContains(response, 'id="prompt"')
        self.assertEqual(response['Content-Language'], 'ta')
        self.assertIn('no-store', response['Cache-Control'])

    def test_public_experience_is_read_only_and_uncached(self):
        response = self.client.get('/api/v1/experience', HTTP_ACCEPT_LANGUAGE='te-IN')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['language'], 'te')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(self.client.post('/api/v1/experience').status_code, 405)
