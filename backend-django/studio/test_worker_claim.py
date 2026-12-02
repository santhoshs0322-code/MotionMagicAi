from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import FieldDoesNotExist
from django.test import TestCase
from django.utils import timezone

from . import worker
from .models import Account, Budget, Job, Quote, Rate


class WorkerClaimTests(TestCase):
    def setUp(self):
        self.account = Account.objects.create(google_sub="worker-test", email="worker@example.test", name="Worker")
        rate = Rate.objects.create(slug="worker-test", title="Test", kind="image", provider_model="fal:qwen-image", unit_cost_paise=20)
        quote = Quote.objects.create(account=self.account, rate=rate, payload={}, payload_hash="x"*64,
            provider_cost_paise=20, overhead_paise=0, markup_bps=0, fee_bps=0, charge_paise=100,
            expires_at=timezone.now()+timedelta(minutes=5))
        budget = Budget.objects.create(day=timezone.now().date(), shard=0, reserved_paise=20)
        self.job = Job.objects.create(account=self.account, quote=quote, budget=budget,
            idempotency_key="worker-test", next_attempt_at=timezone.now())

    def test_claim_does_not_require_account_deletion_field(self):
        original = Account._meta.get_field

        def legacy_field(name):
            if name == "deleted_at":
                raise FieldDoesNotExist(name)
            return original(name)

        with patch.object(Account._meta, "get_field", side_effect=legacy_field):
            job_id, lease, fresh = worker.claim()
        self.assertEqual(job_id, self.job.pk)
        self.assertTrue(fresh)
        self.job.refresh_from_db()
        self.assertEqual(self.job.state, "submitting")
        self.assertEqual(self.job.lease_id, lease)

    def test_inactive_account_cannot_start_queued_generation(self):
        Account.objects.filter(pk=self.account.pk).update(is_active=False)
        self.assertIsNone(worker.claim())
        self.job.refresh_from_db()
        self.assertEqual(self.job.state, "queued")
        self.assertEqual(self.job.attempts, 0)

    def test_already_running_job_can_be_reconciled_for_inactive_account(self):
        Account.objects.filter(pk=self.account.pk).update(is_active=False)
        Job.objects.filter(pk=self.job.pk).update(state="running", provider_id="existing-paid-request")
        job_id, _, fresh = worker.claim()
        self.assertEqual(job_id, self.job.pk)
        self.assertFalse(fresh)
