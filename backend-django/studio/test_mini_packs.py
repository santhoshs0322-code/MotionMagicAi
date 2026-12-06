import io
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from . import billing, web_payments
from .authentication import digest
from .errors import Problem
from .credit_packs import sync_mini_products
from .models import Account, Ledger, Product, Wallet, WebCreditPack


@override_settings(PLAY_ENABLED=True, ENABLE_MINI_PACKS=True,
    BILLING_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=')
class MiniPackTests(TestCase):
    def setUp(self):
        self.account = Account.objects.create(google_sub='mini-user', email='mini@example.test')
        Wallet.objects.create(account=self.account, credit_buckets_version=1)
        sync_mini_products(True)

    def test_each_google_pack_grants_only_its_own_credits_once(self):
        total = 0
        for sku, credits in (('motion_mini_80', 80), ('motion_mini_200', 200)):
            receipt = dict(purchaseState=0, consumptionState=0, quantity=1, orderId='GPA.test-'+sku,
                productId=sku, obfuscatedExternalAccountId=digest(str(self.account.pk)))
            with patch('studio.billing.play_request', side_effect=lambda sku, token, consume=False: {} if consume else receipt):
                first = billing.verify_purchase(self.account, sku, 'test-token-'+sku)
                receipt['consumptionState'] = 1
                second = billing.verify_purchase(self.account, sku, 'test-token-'+sku)
            self.assertEqual(first.pk, second.pk)
            total += credits
            wallet = Wallet.objects.get(account=self.account)
            self.assertEqual((wallet.balance_paise, wallet.topup_balance_paise), (total, total))
        self.assertEqual(Ledger.objects.filter(account=self.account, kind='purchase').count(), 2)

    def test_disabled_mini_pack_cannot_be_bought(self):
        sync_mini_products(False)
        with patch('studio.billing.play_request') as provider:
            with self.assertRaises(Problem): billing.verify_purchase(self.account, 'motion_mini_80', 'test-token')
        provider.assert_not_called()

    @override_settings(PAYU_ENABLED=True, PAYU_KEY='test-key', PAYU_SALT='test-salt', PAYU_MODE='test',
        WEB_PACK_PRICES={2500:149900,5000:0,10000:0,20000:0}, WEB_PUBLIC_URL='https://testserver')
    def test_web_mini_prices_and_order_snapshot_are_server_owned(self):
        call_command('sync_web_packs', stdout=io.StringIO())
        self.assertEqual(WebCreditPack.objects.get(pk='web-80').amount_paise, 4900)
        self.assertEqual(WebCreditPack.objects.get(pk='web-200').amount_paise, 9900)
        data = dict(pack='web-200', phone='9876543210', request_key='mini-order-test')
        first = web_payments.create_order(self.account, data)
        WebCreditPack.objects.filter(pk='web-200').update(amount_paise=19900)
        second = web_payments.create_order(self.account, data)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual((second.amount_paise, second.credits), (9900, 200))
        with self.assertRaises(Problem): web_payments.create_order(self.account, {**data, 'amount_paise':1})
        self.assertFalse(Ledger.objects.filter(account=self.account, kind='purchase').exists())

    @override_settings(PAYU_ENABLED=True, WEB_PACK_PRICES={80:4900,200:9900,2500:0})
    def test_mini_only_sync_preserves_main_pack_prices(self):
        main=WebCreditPack.objects.create(slug='web-2500',title='Existing Creator',credits=2500,amount_paise=159900,enabled=True)
        call_command('sync_web_packs',mini_only=True,stdout=io.StringIO())
        main.refresh_from_db()
        self.assertEqual((main.amount_paise,main.enabled,main.title),(159900,True,'Existing Creator'))
        self.assertEqual(WebCreditPack.objects.get(pk='web-80').amount_paise,4900)
        self.assertEqual(WebCreditPack.objects.get(pk='web-200').amount_paise,9900)
