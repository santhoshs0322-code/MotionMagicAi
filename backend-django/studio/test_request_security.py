import ipaddress
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from .request_security import RequestSecurityMiddleware, OwnerRequestMiddleware, client_ip
from .authentication import rate_limit
from .errors import Problem
from .authentication import issue_token
from .models import Account


@override_settings(EDGE_RATE_LIMIT_ENABLED=True, EDGE_AUTH_RATE=3, EDGE_REQUEST_RATE=8,
                   EDGE_CALLBACK_RATE=6, PROXY_MODE='none')
class RequestSecurityTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.factory = RequestFactory()
        self.downstream = Mock(return_value=HttpResponse('ok'))
        self.guard = RequestSecurityMiddleware(self.downstream)

    def test_random_tokens_and_forged_forwarded_ips_share_one_auth_limit(self):
        for index in range(3):
            request = self.factory.post('/auth/motion-ai/refresh', data='{"refreshToken":"different"}',
                content_type='application/json', HTTP_X_FORWARDED_FOR=f'8.8.8.{index}')
            self.assertEqual(self.guard(request).status_code, 200)
        response = self.guard(self.factory.post('/auth/motion-ai/refresh', data='{}', content_type='application/json'))
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response['Retry-After'], '60')
        self.assertEqual(self.downstream.call_count, 3)

    def test_public_read_limit_runs_before_any_authentication_or_database_work(self):
        for _ in range(8):
            self.assertEqual(self.guard(self.factory.get('/api/v1/wallet')).status_code, 200)
        self.assertEqual(self.guard(self.factory.get('/api/v1/wallet')).status_code, 429)
        self.assertEqual(self.downstream.call_count, 8)

    def test_rotating_ipv6_privacy_addresses_do_not_reset_auth_budget(self):
        for index in range(1,5):
            request = self.factory.post('/auth/motion-ai/refresh', data='{}',content_type='application/json',
                REMOTE_ADDR=f'2001:db8:abcd:1234::{index}')
            self.assertEqual(self.guard(request).status_code, 200 if index<=3 else 429)

    def test_cache_failure_fails_closed_without_leaking_details(self):
        with patch('studio.authentication.cache.add', side_effect=ConnectionError('private redis credential')):
            response = self.guard(self.factory.get('/api/v1/capabilities'))
            health = APIClient().get('/health')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response['Retry-After'], '30')
        self.assertNotIn(b'credential', response.content)
        self.downstream.assert_not_called()
        self.assertEqual(health.status_code, 200)

    def test_oversize_json_is_rejected_before_parsing(self):
        request = self.factory.post('/api/v1/quotes', data='{}', content_type='application/json')
        request.META['CONTENT_LENGTH'] = str(32769)
        self.assertEqual(self.guard(request).status_code, 413)
        self.downstream.assert_not_called()

    def test_compression_and_codec_amplification_are_rejected(self):
        request = self.factory.post('/auth/motion-ai/google/native', data='{}', content_type='application/json')
        request.META['CONTENT_TYPE'] = 'application/json; charset=zlib_codec'
        self.assertEqual(self.guard(request).status_code, 415)
        request = self.factory.post('/app/login/', data='{}', content_type='application/json', HTTP_CONTENT_ENCODING='gzip')
        self.assertEqual(self.guard(request).status_code, 415)
        self.downstream.assert_not_called()

    def test_large_negotiation_headers_and_queries_are_bounded(self):
        self.assertEqual(self.guard(self.factory.get('/api/v1/capabilities', HTTP_ACCEPT='x'*8193)).status_code, 431)
        request = self.factory.get('/api/v1/capabilities')
        request.META['QUERY_STRING'] = 'x'*4097
        self.assertEqual(self.guard(request).status_code, 431)
        self.downstream.assert_not_called()

    def test_negative_or_non_ascii_content_lengths_are_rejected(self):
        for value in ('-1', 'NaN', '9'*13, '\u0661\u0662'):
            request = self.factory.post('/app/payments/', data='{}', content_type='application/json')
            request.META['CONTENT_LENGTH'] = value
            self.assertEqual(self.guard(request).status_code, 400)

    def test_owner_media_uploads_use_separate_proxy_size_limit(self):
        request = self.factory.post('/owner/showcase/', data='{}', content_type='multipart/form-data')
        request.META['CONTENT_LENGTH'] = str(50*1024**2)
        self.assertEqual(self.guard(request).status_code, 200)

    def test_owner_login_cannot_be_used_for_large_unauthenticated_uploads(self):
        request = self.factory.post('/owner/login/',data='{}',content_type='multipart/form-data')
        request.META['CONTENT_LENGTH'] = str(50*1024**2)
        self.assertEqual(self.guard(request).status_code,413)
        self.downstream.assert_not_called()

    @override_settings(OWNER_USERNAME='owner')
    def test_anonymous_admin_post_redirects_without_reading_its_body(self):
        from django.contrib.auth.models import AnonymousUser
        request = self.factory.post('/owner/showcase/',data='{}',content_type='multipart/form-data')
        request.user = AnonymousUser()
        self.assertEqual(OwnerRequestMiddleware(self.downstream)(request).status_code,302)
        self.assertFalse(request._read_started)
        self.downstream.assert_not_called()

    @override_settings(PROXY_MODE='alb')
    def test_public_peer_cannot_spoof_ip_or_https_via_forwarded_headers(self):
        request = self.factory.get('/api/v1/capabilities', REMOTE_ADDR='8.8.8.8',
            HTTP_X_FORWARDED_FOR='1.1.1.1', HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(client_ip(request), '8.8.8.8')
        self.guard(request)
        self.assertNotIn('HTTP_X_FORWARDED_PROTO', request.META)

    @override_settings(PROXY_MODE='alb')
    def test_legacy_trusted_proxy_uses_last_address_only(self):
        request = self.factory.get('/', REMOTE_ADDR='172.18.0.4', HTTP_X_FORWARDED_FOR='spoof, 1.1.1.1')
        self.assertEqual(client_ip(request), '1.1.1.1')

    @override_settings(PROXY_MODE='caddy')
    def test_caddy_uses_sanitized_client_header_and_keeps_clients_separate(self):
        for index in range(1, 5):
            request = self.factory.post('/auth/motion-ai/refresh', data='{}', content_type='application/json',
                REMOTE_ADDR='172.18.0.4', HTTP_X_MOTION_CLIENT_IP=f'8.8.8.{index}', HTTP_X_FORWARDED_FOR='spoof')
            self.assertEqual(client_ip(request), f'8.8.8.{index}')
            self.assertEqual(self.guard(request).status_code, 200)

    @override_settings(PROXY_MODE='caddy', TRUSTED_PROXY_NETWORKS=(ipaddress.ip_network('127.0.0.1/32'),))
    def test_unlisted_internal_peer_cannot_supply_sanitized_client_header(self):
        request = self.factory.get('/', REMOTE_ADDR='172.18.0.4', HTTP_X_MOTION_CLIENT_IP='8.8.8.8')
        self.assertEqual(client_ip(request), '172.18.0.4')

    def test_concurrent_requests_cannot_exceed_one_shared_allowance(self):
        def attempt(_):
            try:
                rate_limit('concurrent-security-proof', 10)
                return 200
            except Problem as error:
                return error.status_code
        with ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(attempt, range(50)))
        self.assertEqual(results.count(200), 10)
        self.assertEqual(results.count(429), 40)

    @override_settings(OWNER_ALLOWED_NETWORKS=(ipaddress.ip_network('1.1.1.1/32'),))
    def test_optional_owner_allowlist_denies_before_authentication(self):
        self.assertEqual(self.guard(self.factory.get('/owner/login/', REMOTE_ADDR='8.8.8.8')).status_code, 403)
        self.downstream.assert_not_called()
        self.assertEqual(self.guard(self.factory.get('/owner/login/', REMOTE_ADDR='1.1.1.1')).status_code, 200)


class AccountRevocationSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.account = Account.objects.create(google_sub='revoke-user',email='revoke@example.test')
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+issue_token(self.account))

    def test_disabling_an_account_invalidates_a_warm_session_immediately(self):
        self.assertEqual(self.client.get('/auth/motion-ai/me').status_code,200)
        Account.objects.filter(pk=self.account.pk).update(is_active=False)
        self.assertEqual(self.client.get('/auth/motion-ai/me').status_code,401)

    def test_token_version_change_invalidates_a_warm_session_immediately(self):
        self.assertEqual(self.client.get('/auth/motion-ai/me').status_code,200)
        Account.objects.filter(pk=self.account.pk).update(token_version=self.account.token_version+1)
        self.assertEqual(self.client.get('/auth/motion-ai/me').status_code,401)
