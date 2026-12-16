from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import account_lifecycle, authentication, services, worker
from .errors import Problem
from .models import Account, AccountLifecycleEvent, Budget, Job, Ledger, OwnerAudit, Quote, Rate, RefreshSession, Wallet, WebSession


@override_settings(AUTH_ENABLED=True, GOOGLE_CLIENT_ID="test.apps.googleusercontent.com", WEB_ENABLED=True,
                   WELCOME_CREDITS=300, OWNER_USERNAME="owner", PROXY_MODE="none")
class AccountLifecycleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.public = APIClient()
        self.profile = dict(sub="google-person-one", email="person@example.test", name="Person")
        response = self.sign_in()
        self.assertEqual(response.status_code, 200)
        self.original = response.json()
        self.account = Account.objects.get(google_sub=self.profile["sub"])
        self.client_api = APIClient()
        self.client_api.credentials(HTTP_AUTHORIZATION="Bearer " + self.original["token"])

    def sign_in(self, profile=None):
        with patch("studio.authentication.verify_google", return_value=profile or self.profile):
            return self.public.post("/auth/motion-ai/google/native", {"app": "motionmagic", "idToken": "verified-google-identity-fixture"}, format="json")

    def delete(self):
        response = self.client_api.post("/api/v1/account/delete", {"confirm": "DELETE"}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.account.refresh_from_db()
        return response

    def challenge(self):
        response = self.sign_in()
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.json()["code"], "account_restore_required")
        self.assertNotIn("token", response.json())
        return response.json()["restore_token"]

    def restore(self, token):
        return self.public.post("/auth/motion-ai/account/restore", {"restoreToken": token, "confirm": True}, format="json")

    def browser_sign_in(self, browser):
        config = browser.get("/app/session/").json()
        profile = dict(self.profile, nonce=config["nonce"])
        with patch("studio.authentication.verify_google", return_value=profile):
            response = browser.post("/app/login/", {"credential": "verified-browser-google-token"},
                content_type="application/json", HTTP_X_CSRFTOKEN=config["csrf"])
        return response, config

    def test_delete_requires_confirmation_and_cannot_target_another_account(self):
        other = Account.objects.create(google_sub="other", email="other@example.test", name="Other")
        for body in ({}, {"confirm": True}, {"confirm": "DELETE", "account": str(other.pk)}):
            self.assertEqual(self.client_api.post("/api/v1/account/delete", body, format="json").status_code, 400)
        self.assertEqual(self.public.post("/api/v1/account/delete", {"confirm": "DELETE"}, format="json").status_code, 401)
        self.delete()
        other.refresh_from_db()
        self.assertTrue(other.is_active)
        self.assertFalse(self.account.is_active)
        self.assertIsNotNone(self.account.deleted_at)

    def test_deletion_immediately_revokes_all_sessions_even_with_a_warm_profile_cache(self):
        browser = Client(enforce_csrf_checks=True)
        login, _ = self.browser_sign_in(browser)
        self.assertEqual(login.status_code, 200)
        cache.set("motion:account:" + authentication.digest(str(self.account.pk)),
            {field: getattr(self.account, field) for field in ("id", "google_sub", "email", "name", "picture", "is_active", "token_version")}, 100)
        self.delete()
        self.assertEqual(self.client_api.get("/api/v1/wallet").status_code, 401)
        self.assertEqual(self.public.post("/auth/motion-ai/refresh", {"refreshToken": self.original["refreshToken"]}, format="json").status_code, 401)
        self.assertFalse(RefreshSession.objects.filter(account=self.account, revoked_at__isnull=True).exists())
        self.assertFalse(WebSession.objects.filter(account=self.account).exists())
        self.assertIsNone(browser.get("/app/session/").json()["user"])

    def test_sign_in_only_offers_recovery_and_confirm_preserves_account_credits_and_welcome_once(self):
        self.delete()
        token = self.challenge()
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_active)
        self.assertEqual(Account.objects.filter(google_sub=self.profile["sub"]).count(), 1)
        response = self.restore(token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["id"], str(self.account.pk))
        self.account.refresh_from_db()
        self.assertTrue(self.account.is_active)
        self.assertIsNone(self.account.deleted_at)
        self.assertFalse(self.account.allow_late_restore)
        self.assertEqual(Wallet.objects.get(account=self.account).balance_paise, 300)
        self.assertEqual(Ledger.objects.filter(account=self.account, kind="welcome").count(), 1)
        self.assertEqual(self.restore(token).status_code, 401)
        self.assertEqual(self.client_api.get("/auth/motion-ai/me").status_code, 401)
        self.assertEqual(AccountLifecycleEvent.objects.filter(account=self.account, kind="restored").count(), 1)

    def test_recovery_token_is_not_an_api_token_and_wrong_channel_tampering_expiry_are_rejected(self):
        self.delete()
        token = self.challenge()
        wrong = APIClient(); wrong.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(wrong.get("/api/v1/wallet").status_code, 401)
        self.assertEqual(self.restore(token + "tampered").status_code, 401)
        with self.assertRaises(Problem):
            account_lifecycle.restore(token, "web", "different-browser")
        import time
        future = time.time() + 601
        with patch("django.core.signing.time.time", return_value=future):
            self.assertEqual(self.restore(token).status_code, 401)
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_active)

    def test_exact_thirty_day_boundary_blocks_same_google_without_creating_a_new_account(self):
        self.delete()
        Account.objects.filter(pk=self.account.pk).update(deleted_at=timezone.now()-timedelta(days=30))
        response = self.sign_in()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "account_deleted")
        self.assertNotIn("restore_token", response.json())
        self.assertEqual(Account.objects.filter(google_sub=self.profile["sub"]).count(), 1)
        other = self.sign_in(dict(sub="new-google", email="new@example.test", name="New"))
        self.assertEqual(other.status_code, 200)
        self.assertNotEqual(other.json()["user"]["id"], str(self.account.pk))

    def test_deadline_is_rechecked_at_confirmation_even_if_challenge_was_issued_in_time(self):
        self.delete()
        token = self.challenge()
        future = self.account.deleted_at + timedelta(days=30)
        with patch("studio.account_lifecycle.timezone.now", return_value=future):
            self.assertEqual(self.restore(token).status_code, 403)
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_active)

    def test_owner_can_allow_and_revoke_late_recovery_with_audited_reason_and_stale_form_protection(self):
        self.delete()
        Account.objects.filter(pk=self.account.pk).update(deleted_at=timezone.now()-timedelta(days=45))
        self.assertEqual(self.sign_in().status_code, 403)
        owner = User.objects.create_superuser("owner", password="test-owner-password")
        self.client.force_login(owner)
        path = f"/owner/accounts/{self.account.pk}/recovery/"
        self.assertContains(self.client.get(path), "Allow recovery after 30 days")
        bad = self.client.post(path, {"allow_late_restore": "on", "expected_version": 999, "reason": "Verified user request"})
        self.assertContains(bad, "account changed", status_code=200)
        self.account.refresh_from_db(); self.assertFalse(self.account.allow_late_restore)
        self.assertEqual(self.client.post(path, {"allow_late_restore": "on", "expected_version": self.account.token_version, "reason": "Verified user request"}).status_code, 302)
        self.account.refresh_from_db(); self.assertTrue(self.account.allow_late_restore)
        token = self.challenge()
        self.assertEqual(self.client.post(path, {"expected_version": self.account.token_version, "reason": "User withdrew request"}).status_code, 302)
        self.assertEqual(self.restore(token).status_code, 401)
        self.account.refresh_from_db()
        self.client.post(path, {"allow_late_restore": "on", "expected_version": self.account.token_version, "reason": "Verified again by owner"})
        self.assertEqual(self.restore(self.challenge()).status_code, 200)
        self.assertEqual(OwnerAudit.objects.filter(action="late_restore_allowed", reference=str(self.account.pk)).count(), 2)

    def test_owner_policy_is_private_csrf_protected_and_cannot_reactivate_administratively_disabled_accounts(self):
        self.delete()
        path = f"/owner/accounts/{self.account.pk}/recovery/"
        self.assertEqual(self.client.get(path, HTTP_AUTHORIZATION="Bearer " + self.original["token"]).status_code, 302)
        self.client.force_login(User.objects.create_superuser("someone-else", password="test-password"))
        self.assertEqual(self.client.post(path, {}).status_code, 403)
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(User.objects.create_superuser("owner", password="owner-password"))
        self.assertEqual(browser.post(path, {}).status_code, 403)
        Account.objects.filter(pk=self.account.pk).update(deleted_at=None, is_active=False)
        response = self.sign_in()
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("restore_token", response.json())

    def test_web_delete_restore_requires_csrf_nonce_and_confirmation_and_restores_same_account(self):
        browser = Client(enforce_csrf_checks=True)
        login, _ = self.browser_sign_in(browser)
        csrf = login.json()["csrf"]
        self.assertEqual(browser.post("/api/v1/account/delete", {"confirm": "DELETE"}, content_type="application/json", HTTP_X_MOTION_ACCOUNT=str(self.account.pk)).status_code, 403)
        deleted = browser.post("/api/v1/account/delete", {"confirm": "DELETE"}, content_type="application/json", HTTP_X_CSRFTOKEN=csrf, HTTP_X_MOTION_ACCOUNT=str(self.account.pk))
        self.assertEqual(deleted.status_code, 200)
        blocked, config = self.browser_sign_in(browser)
        self.assertEqual(blocked.status_code, 409)
        token = blocked.json()["restore_token"]
        self.assertEqual(self.restore(token).status_code, 401)
        data = {"restore_token": token, "confirm": True}
        self.assertEqual(browser.post("/app/account/restore/", data, content_type="application/json").status_code, 403)
        other = Client(enforce_csrf_checks=True); other_config = other.get("/app/session/").json()
        self.assertEqual(other.post("/app/account/restore/", data, content_type="application/json", HTTP_X_CSRFTOKEN=other_config["csrf"]).status_code, 401)
        restored = browser.post("/app/account/restore/", data, content_type="application/json", HTTP_X_CSRFTOKEN=config["csrf"])
        self.assertEqual(restored.status_code, 200, restored.content)
        self.assertEqual(restored.json()["user"]["id"], str(self.account.pk))
        self.assertEqual(Ledger.objects.filter(account=self.account, kind="welcome").count(), 1)

    def test_queued_jobs_release_holds_without_charging_and_stale_submit_cannot_start(self):
        rate = Rate.objects.create(slug="test-image", title="Test", kind="image", provider_model="fal:qwen-image", unit_cost_paise=20)
        quote = Quote.objects.create(account=self.account, rate=rate, payload={}, payload_hash="x"*64,
            provider_cost_paise=20, overhead_paise=0, markup_bps=0, fee_bps=0, charge_paise=100, expires_at=timezone.now()+timedelta(minutes=5))
        bucket = Budget.objects.create(day=timezone.now().date(), shard=0, reserved_paise=20)
        job = Job.objects.create(account=self.account, quote=quote, budget=bucket, idempotency_key="queued-test", next_attempt_at=timezone.now())
        Wallet.objects.filter(account=self.account).update(held_paise=100)
        stale = Account.objects.get(pk=self.account.pk)
        self.delete()
        job.refresh_from_db(); self.assertEqual(job.state, "cancelled"); self.assertEqual(job.charged_paise, 0)
        wallet = Wallet.objects.get(account=self.account)
        self.assertEqual(wallet.balance_paise, 300); self.assertEqual(wallet.held_paise, 0)
        with self.assertRaises(Problem):
            services.submit_job(stale, quote.pk, "stale-submit")
        self.assertIsNone(worker.claim())
