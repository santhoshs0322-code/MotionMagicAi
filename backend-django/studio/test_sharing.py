from datetime import timedelta
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .authentication import issue_token
from .models import Account, Asset, Budget, CreationShare, Job, Quote, Rate


@override_settings(WEB_ENABLED=True, WEB_PUBLIC_URL="https://studio.example.test", S3_BUCKET="test-shares")
class CreationSharingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.sender, self.recipient, self.other = [
            Account.objects.create(google_sub=name, name=name, email=f"{name}@example.test")
            for name in ("Sender", "Recipient", "Other")
        ]
        self.source = Asset.objects.create(account=self.sender, key=f"accounts/{self.sender.pk}/image/generated/result.png",
                                           mime="image/png", size=100, ready=True)
        now = timezone.now()
        rate = Rate.objects.create(slug="share-fixture", kind="image", title="Image", provider_model="test", unit_cost_paise=1)
        quote = Quote.objects.create(account=self.sender, rate=rate, payload={"kind": "image", "prompt": "Private prompt"},
                                     payload_hash="test", provider_cost_paise=1, overhead_paise=0, markup_bps=0,
                                     fee_bps=0, charge_paise=1, expires_at=now)
        self.job = Job.objects.create(account=self.sender, quote=quote, output=self.source, state="succeeded",
                                     budget=Budget.objects.create(day=now.date(), shard=0),
                                     idempotency_key="test-share", next_attempt_at=now)
        self.s3 = Mock()
        self.s3.generate_presigned_url.return_value = "https://test-shares.s3.amazonaws.com/fixture"
        storage = patch("studio.storage.client", return_value=self.s3)
        storage.start()
        self.addCleanup(storage.stop)

    def client_for(self, account):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(account))
        return client

    def create_invite(self, recipient=None):
        payload = {"job_id": str(self.job.pk)}
        if recipient:
            payload["recipient_code"] = self.client_for(recipient).get("/api/v1/shares").json()["share_code"]
        response = self.client_for(self.sender).post("/api/v1/shares", payload, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def accept(self, account, identifier):
        return self.client_for(account).post("/api/v1/shares/accept", {"code": str(identifier)}, format="json")

    def test_direct_share_copies_only_output_and_copy_has_independent_ownership(self):
        self.assertNotIn("link", self.create_invite(self.recipient))
        invitation = CreationShare.objects.get()
        recipient = self.client_for(self.recipient)
        inbox = recipient.get("/api/v1/shares")
        self.assertEqual(inbox.json()["results"][0]["id"], str(invitation.pk))
        self.assertNotContains(inbox, "Private prompt")
        self.assertNotContains(inbox, str(self.source.pk))
        self.assertEqual(self.client_for(self.other).get("/api/v1/shares").json()["results"], [])
        self.assertEqual(self.accept(self.other, invitation.pk).status_code, 404)
        accepted = self.accept(self.recipient, invitation.pk)
        self.assertEqual(accepted.status_code, 200, accepted.content)
        copied = Asset.objects.get(pk=accepted.json()["item"]["asset_id"])
        self.assertEqual(copied.account_id, str(self.recipient.pk))
        self.assertTrue(copied.key.startswith(f"accounts/{self.recipient.pk}/image/shared/"))
        self.assertEqual(self.s3.copy_object.call_args.kwargs["CopySource"]["Key"], self.source.key)
        self.assertEqual(self.accept(self.recipient, invitation.pk).json()["item"]["asset_id"], str(copied.pk))
        self.s3.copy_object.assert_called_once()
        self.source.deleted = True
        self.source.save(update_fields=["deleted"])
        self.assertEqual(recipient.get(f"/api/v1/assets/{copied.pk}").status_code, 200)
        self.assertEqual(self.client_for(self.sender).get(f"/api/v1/assets/{copied.pk}").status_code, 404)

    def test_link_is_one_use_and_cannot_be_redeemed_by_sender(self):
        link = self.create_invite()["link"]
        invitation = CreationShare.objects.get()
        self.assertEqual(link, f"https://studio.example.test/app/#share={invitation.pk}")
        self.assertEqual(self.accept(self.sender, invitation.pk).status_code, 404)
        self.assertEqual(self.accept(self.recipient, invitation.pk).status_code, 200)
        self.assertEqual(self.accept(self.other, invitation.pk).status_code, 404)
        self.s3.copy_object.assert_called_once()

    def test_expired_declined_and_unready_creations_cannot_be_shared(self):
        self.create_invite(self.recipient)
        invite = CreationShare.objects.get()
        self.assertEqual(self.client_for(self.recipient).delete(f"/api/v1/shares/{invite.pk}").status_code, 200)
        self.assertEqual(self.accept(self.recipient, invite.pk).status_code, 404)
        self.create_invite()
        expired = CreationShare.objects.get(recipient__isnull=True)
        CreationShare.objects.filter(pk=expired.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.accept(self.recipient, expired.pk).status_code, 404)
        endpoint = "/api/v1/shares"
        payload = {"job_id": str(self.job.pk)}
        self.assertEqual(self.client_for(self.other).post(endpoint, payload, format="json").status_code, 404)
        Job.objects.filter(pk=self.job.pk).update(state="failed")
        self.assertEqual(self.client_for(self.sender).post(endpoint, payload, format="json").status_code, 404)
        self.s3.copy_object.assert_not_called()

    def test_failed_copy_leaves_link_unclaimed_and_can_retry(self):
        self.create_invite()
        invite = CreationShare.objects.get()
        self.s3.copy_object.side_effect = ClientError({"Error": {"Code": "AccessDenied"}}, "CopyObject")
        self.assertEqual(self.accept(self.recipient, invite.pk).status_code, 503)
        invite.refresh_from_db()
        self.assertIsNone(invite.received_asset_id)
        self.assertIsNone(invite.recipient_id)
        self.s3.copy_object.side_effect = None
        self.assertEqual(self.accept(self.recipient, invite.pk).status_code, 200)
