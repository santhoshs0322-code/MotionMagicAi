import base64
import json
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from . import authentication, billing
from .errors import Problem
from .models import Account, Ledger, Product, Purchase, Wallet


@override_settings(PLAY_PUBSUB_AUDIENCE='https://api.example.test/api/v1/billing/play-notifications',
    PLAY_PUBSUB_SERVICE_ACCOUNT='push@example.iam.gserviceaccount.com', PLAY_PACKAGE='example.motionmagic',
    BILLING_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=')
class NotificationSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.account = Account.objects.create(google_sub='notification-user', email='notice@example.test')
        Wallet.objects.create(account=self.account, balance_paise=80, topup_balance_paise=80, credit_buckets_version=1)
        product = Product.objects.create(sku='motion_mini_80', title='Mini', credit_paise=80)
        self.token = 'a-store-token-for-this-account'
        self.purchase = Purchase.objects.create(account=self.account, product=product,
            token_hash=authentication.digest(self.token), token_encrypted=billing.cipher().encrypt(self.token.encode()).decode(),
            order_id='GPA.notification-test', credit_paise=80)
        self.identity = patch('studio.play_notifications.billing_claims', return_value={
            'email':'push@example.iam.gserviceaccount.com', 'email_verified':True})
        self.claims = self.identity.start()
        self.addCleanup(self.identity.stop)

    def post(self, message_id='message-one', kind='voidedPurchaseNotification', package='example.motionmagic'):
        event = dict(packageName=package, **{kind:dict(purchaseToken=self.token)})
        message = dict(messageId=message_id, data=base64.b64encode(json.dumps(event).encode()).decode())
        return self.client.post('/api/v1/billing/play-notifications', dict(message=message), format='json', HTTP_AUTHORIZATION='Bearer '+'x'*30)

    def test_failed_verification_is_retryable_and_only_success_is_deduplicated(self):
        with patch('studio.billing.reconcile_purchase', side_effect=[Problem('upstream unavailable',503), None]) as verify:
            self.assertEqual(self.post().status_code, 503)
            self.assertEqual(self.post().status_code, 204)
            self.assertEqual(self.post().status_code, 204)
        self.assertEqual(verify.call_count, 2)

    def test_voided_purchase_is_verified_and_refunded_exactly_once(self):
        with patch('studio.billing.play_request', return_value={'purchaseState':1}) as google:
            self.assertEqual(self.post('refund-event-one').status_code, 204)
            self.assertEqual(self.post('refund-event-two').status_code, 204)
        self.assertEqual(google.call_count, 2)
        self.assertEqual(Wallet.objects.get(account=self.account).balance_paise, 0)
        self.assertEqual(Ledger.objects.filter(account=self.account, kind='refund').count(), 1)

    def test_purchase_notification_never_grants_credits_from_its_payload(self):
        with patch('studio.billing.play_request', return_value={'purchaseState':0,'consumptionState':1}):
            self.assertEqual(self.post(kind='oneTimeProductNotification').status_code, 204)
        self.assertEqual(Wallet.objects.get(account=self.account).balance_paise, 80)
        self.assertFalse(Ledger.objects.filter(kind='purchase').exists())

    def test_wrong_sender_or_non_boolean_verification_cannot_process_receipts(self):
        with patch('studio.billing.reconcile_purchase') as verify:
            for claims in ({'email':'attacker@example.test','email_verified':True},
                           {'email':'push@example.iam.gserviceaccount.com','email_verified':'true'}):
                self.claims.return_value = claims
                self.assertEqual(self.post().status_code, 401)
            verify.assert_not_called()

    def test_other_app_and_oversized_message_id_are_rejected(self):
        with patch('studio.billing.reconcile_purchase') as verify:
            self.assertEqual(self.post(package='other.application').status_code, 400)
            self.assertEqual(self.post(message_id='x'*129).status_code, 400)
            verify.assert_not_called()

    def test_test_notification_acknowledges_without_store_calls(self):
        with patch('studio.billing.play_request') as google:
            self.assertEqual(self.post(kind='testNotification').status_code, 204)
            google.assert_not_called()
