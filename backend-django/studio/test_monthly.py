import base64
import json
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import billing
from .authentication import digest, issue_token
from .errors import Problem
from .models import Account, Ledger, Subscription
from .video_studio_plans import PRODUCTS, assigned_plan, billing_period, monthly_checkout


@override_settings(VIDEO_STUDIO_ENABLED=True, VIDEO_STUDIO_PLAY_MONTHLY=True,
                   VIDEO_STUDIO_TESTER_EMAILS={"subscriber@example.test"}, VIDEO_STUDIO_TEST_PLAN="",
                   PLAY_ENABLED=True, USD_INR_RATE=95, CREDIT_ONLY_MODE=True, SUBSCRIPTIONS_ENABLED=False,
                   BILLING_ENCRYPTION_KEY="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")
class MonthlyTests(TestCase):
    def setUp(self):
        self.user = Account.objects.create(google_sub="monthly", email="subscriber@example.test")
        self.sku = "motion_creator_monthly"
        self.token = "test-token-monthly"
        self.api = APIClient()
        self.api.credentials(HTTP_X_MOTION_FLOW="studio-monthly-v1", HTTP_AUTHORIZATION="Bearer " + issue_token(self.user))
        self.line = dict(productId=self.sku, latestSuccessfulOrderId="GPA.1",
                         expiryTime=(timezone.now() + timedelta(days=30)).isoformat(),
                         offerDetails={"basePlanId": "monthly"}, autoRenewingPlan={"autoRenewEnabled": True})
        self.data = dict(subscriptionState="SUBSCRIPTION_STATE_ACTIVE", lineItems=[self.line],
                         externalAccountIdentifiers={"obfuscatedExternalAccountId": digest(str(self.user.pk))})
        for name in ("play_subscription_request", "acknowledge_subscription"):
            mock = patch.object(billing, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.play_subscription_request.return_value = self.data

    def verify(self):
        return billing.verify_subscription(self.user, self.sku, self.token)

    def test_monthly_only_for_testers(self):
        self.assertEqual(len(PRODUCTS), 5)
        self.assertTrue(monthly_checkout(self.user))
        self.assertEqual(assigned_plan(self.user), "free")
        with override_settings(VIDEO_STUDIO_TEST_PLAN="max"):
            self.assertFalse(monthly_checkout(self.user))
        with override_settings(VIDEO_STUDIO_TESTER_EMAILS=set()):
            self.assertFalse(monthly_checkout(self.user))
            with self.assertRaises(Problem):
                self.verify()
            self.play_subscription_request.assert_not_called()

    def test_verified_creator_does_not_grant_legacy_credits(self):
        response = self.api.post("/api/v1/billing/subscriptions/verify", dict(
            product_id=self.sku, purchase_token=self.token), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["subscription"]["credits_per_period"], 0)
        self.acknowledge_subscription.assert_called_once()
        self.data["acknowledgementState"] = "ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED"
        self.verify()
        self.acknowledge_subscription.assert_called_once()
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertFalse(Ledger.objects.exists())
        self.assertEqual(assigned_plan(self.user), "creator")
        first = billing_period(self.user, "creator")[0]
        self.line["latestSuccessfulOrderId"] = "GPA.2"
        billing.reconcile_subscription(Subscription.objects.get())
        self.assertNotEqual(first, billing_period(self.user, "creator")[0])
        result = self.api.get("/api/v2/video-studio/plans")
        self.assertTrue(result.data["checkout_enabled"])
        self.assertEqual(result.data["plan_mode"]["play_product"], self.sku)

    @override_settings(PLAY_PUBSUB_AUDIENCE="https://example.test", PLAY_PACKAGE="test.motion",
                       PLAY_PUBSUB_SERVICE_ACCOUNT="push@example.test")
    @patch("studio.play_notifications.billing_claims", return_value={"email":"push@example.test", "email_verified":True})
    def test_rtdn_recovers_missing_callback_and_deduplicates(self, _claims):
        def send(message_id, kind):
            payload = dict(packageName="test.motion", subscriptionNotification=dict(
                purchaseToken=self.token, notificationType=kind))
            data = base64.b64encode(json.dumps(payload).encode()).decode()
            return APIClient().post("/api/v1/billing/play-notifications", dict(
                message=dict(messageId=message_id, data=data)), format="json",
                HTTP_AUTHORIZATION="Bearer " + "x"*30)
        self.assertEqual(send("monthly-purchase", 4).status_code, 204)
        self.assertEqual(send("monthly-purchase", 4).status_code, 204)
        self.assertEqual(assigned_plan(self.user), "creator")
        self.acknowledge_subscription.assert_called_once()
        self.data["subscriptionState"] = "SUBSCRIPTION_STATE_EXPIRED"
        self.assertEqual(send("monthly-revoke", 12).status_code, 204)
        self.assertEqual(assigned_plan(self.user), "free")

    def test_ack_failure_retry_and_cancelled_expiry(self):
        self.acknowledge_subscription.side_effect = [Problem("Retry", 503), None]
        with self.assertRaises(Problem):
            self.verify()
        self.verify()
        self.assertEqual(Subscription.objects.count(), 1)
        self.data["subscriptionState"] = "SUBSCRIPTION_STATE_CANCELED"
        self.line["autoRenewingPlan"]["autoRenewEnabled"] = False
        self.line["expiryTime"] = (timezone.now() - timedelta(minutes=1)).isoformat()
        self.assertFalse(self.verify().auto_renewing)
        self.assertEqual(assigned_plan(self.user), "free")

    @override_settings(FAL_ONLY=False, GATEWAY_URL="https://gateway.test", GATEWAY_TOKEN="test",
                       S3_BUCKET="bucket", DAILY_PROVIDER_BUDGET_PAISE=10000, BUDGET_SHARDS=1)
    def test_old_and_internal_builds_share_login_but_not_billing_flow(self):
        from .models import Rate, Wallet
        self.verify()
        Wallet.objects.filter(account=self.user).update(balance_paise=500, topup_balance_paise=500, credit_buckets_version=1)
        Rate.objects.create(slug="test-image", title="Test image", kind="image", enabled=True,
                            provider_model="gateway/image", unit_cost_paise=1, max_units=1)
        old = APIClient()
        old.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(self.user))
        plans = "/api/v2/video-studio/plans"
        self.assertEqual(old.get(plans).status_code, 404)
        self.assertEqual(self.api.get(plans).data["plan_mode"]["current"], "creator")
        self.assertEqual(old.get("/api/v1/billing/entitlement").data["subscriptions"], [])
        data = {"service": "test-image", "prompt": "A forest"}
        legacy = old.post("/api/v1/quotes", data, format="json")
        internal = self.api.post("/api/v1/quotes", data, format="json")
        self.assertEqual(legacy.status_code, 200, legacy.data)
        self.assertGreater(legacy.data["maximum_credits"], 0)
        self.assertEqual(internal.data["maximum_credits"], 0)
        def submit(client, quote, key):
            return client.post("/api/v1/jobs", {"quote_id": quote.data["id"]},
                               format="json", HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual(submit(old, internal, "wrong-build-1").status_code, 409)
        self.assertEqual(submit(self.api, legacy, "wrong-build-2").status_code, 409)
        result = submit(old, legacy, "old-build-1")
        self.assertEqual(result.status_code, 202, result.data)
        self.assertEqual(Wallet.objects.get(account=self.user).held_paise, legacy.data["maximum_credits"])

    def test_lifecycle(self):
        for state, tier in [("ACTIVE","creator"), ("IN_GRACE_PERIOD","creator"), ("ON_HOLD","free"),
                            ("ACTIVE","creator"), ("CANCELED","creator"), ("EXPIRED","free")]:
            self.data["subscriptionState"] = "SUBSCRIPTION_STATE_" + state
            self.verify()
            self.assertEqual(assigned_plan(self.user), tier)

    def test_replacement_cannot_reactivate_old_token(self):
        old = self.verify()
        self.data["linkedPurchaseToken"] = self.token
        self.sku = self.line["productId"] = "motion_pro_monthly"
        self.line["latestSuccessfulOrderId"] = "GPA.new"
        self.token = "new-token-monthly"
        self.verify()
        self.assertEqual(assigned_plan(self.user), "pro")
        self.line["productId"] = old.product_id
        billing.reconcile_subscription(old)
        self.assertTrue(Subscription.objects.get(pk=old.pk).replaced)
        self.assertEqual(assigned_plan(self.user), "pro")

    def test_deferred_downgrade_preserves_period_then_switches_on_renewal(self):
        old = self.verify()
        period = billing_period(self.user, "creator")[0]
        self.data["linkedPurchaseToken"] = self.token
        self.token = "deferred-token-001"
        target = "motion_starter_monthly"
        self.line["autoRenewingPlan"]["autoRenewEnabled"] = False
        self.line["deferredItemReplacement"] = {"productId": target}
        self.line["latestSuccessfulOrderId"] = "GPA.transfer"
        future = dict(productId=target, offerDetails={"basePlanId": "monthly"},
                      autoRenewingPlan={"autoRenewEnabled": True})
        self.data["lineItems"].insert(0, future)
        pending = self.verify()
        self.assertEqual(pending.product_id, self.sku)
        self.assertEqual(pending.pending_product_id, target)
        self.acknowledge_subscription.assert_called_with(self.sku, self.token)
        self.assertTrue(Subscription.objects.get(pk=old.pk).replaced)
        self.assertEqual(assigned_plan(self.user), "creator")
        billing.verify_subscription(self.user, target, self.token)
        self.assertEqual(billing_period(self.user, "creator")[0], period)
        mode = self.api.get("/api/v2/video-studio/plans").data["plan_mode"]
        self.assertEqual(mode["pending_product"], target)
        self.assertTrue(mode["deferred_changes"])
        self.line["expiryTime"] = (timezone.now() - timedelta(seconds=1)).isoformat()
        self.line.pop("deferredItemReplacement")
        with self.assertRaises(Problem):
            billing.reconcile_subscription(pending)
        future.update(expiryTime=(timezone.now() + timedelta(days=30)).isoformat(),
                      latestSuccessfulOrderId="GPA.renewal")
        billing.reconcile_subscription(pending)
        pending.refresh_from_db()
        self.assertEqual(pending.product_id, target)
        self.assertIsNone(pending.pending_product_id)
        self.assertEqual(assigned_plan(self.user), "starter")
        renewed = billing_period(self.user, "starter")[0]
        self.assertNotEqual(renewed, period)
        billing.verify_subscription(self.user, target, self.token)
        self.assertEqual(billing_period(self.user, "starter")[0], renewed)
        self.assertFalse(Ledger.objects.exists())

    def test_reject_unpaid_wrong_period_and_wrong_account(self):
        for state in ["PENDING", "PENDING_PURCHASE_CANCELED"]:
            self.data["subscriptionState"] = "SUBSCRIPTION_STATE_" + state
            with self.assertRaises(Problem):
                self.verify()
        self.data["subscriptionState"] = "SUBSCRIPTION_STATE_ACTIVE"
        self.line["offerDetails"]["basePlanId"] = "yearly"
        with self.assertRaises(Problem):
            self.verify()
        self.line["offerDetails"]["basePlanId"] = "monthly"
        self.data["externalAccountIdentifiers"] = {}
        with self.assertRaises(Problem):
            self.verify()
        self.acknowledge_subscription.assert_not_called()
        self.assertFalse(Subscription.objects.exists())
