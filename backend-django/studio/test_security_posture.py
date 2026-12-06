import io
import json
from unittest.mock import Mock, patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from . import web_payments
from .errors import Problem
from .models import Account, Wallet, WebCreditPack, Ledger


class PostureTests(SimpleTestCase):
    def test_report_does_not_print_connection_credentials_or_keys(self):
        output = io.StringIO()
        with override_settings(REDIS_URL='rediss://user:never-print-this@example.invalid:6379/0', JWT_SECRET='never-print-jwt-secret'):
            call_command('security_posture', '--json', stdout=output)
        self.assertNotIn('never-print', output.getvalue())
        report = json.loads(output.getvalue())
        self.assertTrue(any(c['check']=='s3_public_access' and c['status']=='WARN' for c in report['checks']))

    def test_strict_report_rejects_testing_configuration(self):
        with self.assertRaises(CommandError):
            call_command('security_posture', '--strict', stdout=io.StringIO())

    def test_cloud_inspection_is_read_only_and_flags_public_bucket(self):
        s3 = Mock()
        s3.get_public_access_block.return_value = dict(PublicAccessBlockConfiguration=dict(BlockPublicAcls=False))
        s3.get_bucket_policy_status.return_value = dict(PolicyStatus=dict(IsPublic=True))
        output = io.StringIO()
        with patch('studio.storage.client', return_value=s3):
            call_command('security_posture', '--check-cloud', '--json', stdout=output)
        report = json.loads(output.getvalue())
        self.assertTrue(any(c['check']=='s3_public_access' and c['status']=='FAIL' for c in report['checks']))
        self.assertEqual({c[0] for c in s3.method_calls}, {'get_public_access_block','get_bucket_policy_status'})


@override_settings(PAYU_ENABLED=True, PAYU_MODE='live', PAYU_ALLOW_LIVE=True, PAYU_KEY='test-key',
                   PAYU_SALT='test-salt', WEB_ENABLED=True, WEB_PUBLIC_URL='https://testserver')
class WebCurrencySecurityTests(TestCase):
    def setUp(self):
        self.account = Account.objects.create(google_sub='currency-test',email='currency@example.test')
        Wallet.objects.create(account=self.account, credit_buckets_version=1)
        self.pack = WebCreditPack.objects.create(slug='web-200',title='Image Plus',credits=200,amount_paise=9900,enabled=True)
        self.order = web_payments.create_order(self.account,dict(pack='web-200',phone='9876543210',request_key='currency-security'))

    def test_domestic_checkout_does_not_request_multicurrency_api(self):
        fields = web_payments.checkout_fields(self.order)
        self.assertNotIn('transactionCurrency', fields)
        self.assertEqual(fields['amount'], '99.00')

    def test_contradictory_currency_metadata_never_grants_credits(self):
        result = dict(txnid=self.order.pk.hex,status='success',unmappedstatus='captured',mihpayid='123456789',amt='99.00',
            udf1=str(self.account.pk),udf2=self.pack.pk,udf3='live',email=self.account.email,
            productinfo='MotionMagic AI 200 credits',currency='INR',transactionCurrency='USD')
        with patch('studio.web_payments.api',return_value={'transaction_details':{self.order.pk.hex:result}}):
            with self.assertRaises(Problem):web_payments.reconcile(self.order)
        self.assertEqual(Wallet.objects.get(account=self.account).balance_paise,0)
        self.assertFalse(Ledger.objects.filter(kind='purchase').exists())
