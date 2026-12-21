from datetime import timedelta
import uuid
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .authentication import issue_token
from .models import Account, Asset, Budget, ContentReport, CreationShare, Job, Quote, Rate


@override_settings(OWNER_USERNAME="owner")
class ContentReportTests(TestCase):
    endpoint = "/api/v1/content-reports"
    queue = "/owner/content-reports/"

    def setUp(self):
        cache.clear()
        self.creator = Account.objects.create(google_sub="creator", email="santhoshsam724@gmail.com")
        self.recipient = Account.objects.create(google_sub="recipient", email="recipient@example.test")
        self.stranger = Account.objects.create(google_sub="stranger", email="stranger@example.test")
        rate = Rate.objects.create(slug="report-rate", title="Report test", kind="image", unit_cost_paise=4)
        quote = Quote.objects.create(account=self.creator, rate=rate, payload={"model": "example-model"}, payload_hash="test",
            provider_cost_paise=4, overhead_paise=0, markup_bps=0, fee_bps=0, charge_paise=4, expires_at=timezone.now())
        budget = Budget.objects.create(day=timezone.localdate(), shard=0)
        self.asset = self.make_asset(self.creator)
        self.job = Job.objects.create(account=self.creator, quote=quote, state="succeeded", output=self.asset,
            next_attempt_at=timezone.now(), budget=budget, idempotency_key="generation")

    def make_asset(self, account):
        return Asset.objects.create(account=account, key=f"accounts/{account.pk}/image/generated/{uuid.uuid4()}.png",
            mime="image/png", size=100, ready=True)

    def report(self, account=None, **fields):
        client = APIClient()
        if account:
            client.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(account))
        return client.post(self.endpoint, {"reason": "hate", **fields}, format="json")

    def test_owner_of_completed_creation_can_report_once_and_owner_can_review(self):
        first = self.report(self.creator, job_id=str(self.job.pk), details="A harmful image")
        duplicate = self.report(self.creator, job_id=str(self.job.pk))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), duplicate.json())
        report = ContentReport.objects.get()
        self.assertEqual((str(report.reporter_id), report.asset_id, report.job_id),
                         (str(self.creator.pk), self.asset.pk, self.job.pk))
        self.assertRedirects(self.client.get(self.queue), "/owner/login/", fetch_redirect_response=False)
        self.client.force_login(User.objects.create_superuser("owner", password="owner-test-password"))
        self.assertContains(self.client.get(self.queue), "A harmful image")
        with patch("studio.owner.storage.download", return_value="https://example.test/download") as download:
            response = self.client.get(f"{self.queue}{report.pk}/media/")
            self.assertEqual(response["Location"], "https://example.test/download")
            download.assert_called_once_with(self.asset)
        self.assertRedirects(self.client.post(f"{self.queue}{report.pk}/review/"), self.queue)
        self.assertContains(self.client.get(self.queue + "?status=reviewed"), "A harmful image")

    def test_report_requires_authentication_ownership_and_a_valid_reason(self):
        self.assertIn(self.report(job_id=str(self.job.pk)).status_code, (401, 403))
        self.assertEqual(self.report(self.stranger, job_id=str(self.job.pk)).status_code, 404)
        self.assertEqual(self.report(self.creator, job_id=str(self.job.pk), reason=["hate"]).status_code, 400)
        self.assertEqual(self.report(self.creator, job_id=str(self.job.pk), details="a" * 1001).status_code, 400)
        self.assertFalse(ContentReport.objects.exists())

    def test_only_the_share_recipient_can_report_the_received_copy(self):
        received = self.make_asset(self.recipient)
        CreationShare.objects.create(sender=self.creator, recipient=self.recipient, source=self.asset,
            received_asset=received, expires_at=timezone.now() + timedelta(days=1))
        self.assertEqual(self.report(self.stranger, shared_asset_id=str(received.pk)).status_code, 404)
        self.assertEqual(self.report(self.recipient, shared_asset_id=str(received.pk)).status_code, 200)
        report = ContentReport.objects.get()
        self.assertEqual((str(report.reporter_id), report.asset_id, report.job_id),
                         (str(self.recipient.pk), self.asset.pk, self.job.pk))
