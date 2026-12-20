from datetime import datetime, time, timedelta, timezone
import io
from unittest.mock import patch
import uuid

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient
from PIL import Image

from .authentication import issue_token
from . import bundled_templates
from .daily_inspiration import PRESET_SEQUENCE, ScheduleForm, send_due
from .models import Account, DailyInspirationInstallation, DailyInspirationSchedule, Rate, ShowcaseTemplate


@override_settings(FCM_PROJECT_ID="example-project", FCM_CREDENTIALS_FILE="/run/firebase/fcm.json")
class DailyInspirationTests(TestCase):
    def setUp(self):
        self.schedule = DailyInspirationSchedule.objects.create(enabled=True, send_time=time(19))
        self.due = datetime(2026, 12, 20, 13, 30, tzinfo=timezone.utc)

    @patch("studio.daily_inspiration.send_to_firebase", return_value=True)
    def test_uses_india_time_and_dispatches_once_per_date(self, deliver):
        self.assertFalse(send_due(self.due - timedelta(minutes=1)))
        self.assertTrue(send_due(self.due))
        self.assertFalse(send_due(self.due + timedelta(hours=1)))
        deliver.assert_called_once()
        self.assertEqual(deliver.call_args.args[-1], 5 * 60 * 60)
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.last_status, "sent")
        self.assertTrue(send_due(self.due + timedelta(days=1)))

    @patch("studio.daily_inspiration.send_to_firebase", side_effect=TimeoutError)
    def test_ambiguous_failure_does_not_resend_on_same_day(self, deliver):
        self.assertFalse(send_due(self.due))
        self.assertFalse(send_due(self.due))
        deliver.assert_called_once()
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.last_status, "failed")

    @override_settings(FCM_CREDENTIALS_FILE="")
    @patch("studio.daily_inspiration.send_to_firebase")
    def test_missing_credentials_block_enabling_and_dispatch(self, deliver):
        form = ScheduleForm({"enabled": True, "send_time": "19:00", "title": "Daily title", "message": "Daily message",
                             "destination": "home", "image_source": "none"})
        self.assertFalse(form.is_valid())
        self.assertIn("enabled", form.errors)
        self.assertFalse(send_due(self.due))
        deliver.assert_not_called()

    @override_settings(OWNER_USERNAME="owner")
    def test_owner_can_enable_and_disable_popup_independently_of_daily_sending(self):
        path = "/owner/daily-inspiration/"
        endpoint = "/api/v1/daily-inspiration"
        self.schedule.last_attempt_on = self.due.date()
        self.schedule.last_status = "sent"
        self.schedule.save(update_fields=["last_attempt_on", "last_status"])
        android = APIClient()
        self.assertIn(android.get(endpoint).status_code, (401, 403))
        account = Account.objects.create(google_sub="daily-offer-fixture", email="daily@example.test")
        android.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(account))
        self.assertEqual(android.get(endpoint).json(), {"ok": True, "offer_enabled": False})
        data = {"send_time": "19:00", "title": "Title", "message": "Message", "offer_enabled": "on",
                "destination": "home", "image_source": "none"}
        self.assertRedirects(android.post(path, data), "/owner/login/", fetch_redirect_response=False)

        self.client.force_login(User.objects.create_superuser("owner", password="owner-test-password"))
        self.assertContains(self.client.get(path), "Show the Android opt-in prompt")
        self.assertRedirects(self.client.post(path, data), path)
        self.assertEqual(android.get(endpoint).json(), {"ok": True, "offer_enabled": True})
        self.schedule.refresh_from_db()
        self.assertFalse(self.schedule.enabled)
        self.assertEqual((self.schedule.last_attempt_on, self.schedule.last_status), (self.due.date(), "sent"))
        del data["offer_enabled"]
        self.assertRedirects(self.client.post(path, data), path)
        self.assertEqual(android.get(endpoint).json(), {"ok": True, "offer_enabled": False})


@override_settings(OWNER_USERNAME="owner", FCM_PROJECT_ID="example-project", FCM_CREDENTIALS_FILE="/run/firebase/fcm.json")
class DailyInspirationAttachmentTests(TestCase):
    endpoint = "/owner/daily-inspiration/"

    def setUp(self):
        self.client.force_login(User.objects.create_superuser("owner", password="owner-test-password"))
        self.fields = {"send_time": "19:00", "title": "Daily title", "message": "Daily message",
                       "destination": "home", "image_source": "none"}

    def save(self, **changes):
        return self.client.post(self.endpoint, {**self.fields, **changes})

    @patch("studio.daily_inspiration.send_to_firebase", return_value=True)
    def test_rotation_delivers_twenty_presets_then_starts_at_one(self, deliver):
        self.assertRedirects(self.save(enabled="on", rotate_presets="on"), self.endpoint)
        due = datetime(2026, 12, 20, 13, 30, tzinfo=timezone.utc)
        self.assertEqual(len(PRESET_SEQUENCE), 20)
        for day, preset in enumerate((*PRESET_SEQUENCE, PRESET_SEQUENCE[0])):
            with self.subTest(day=day):
                self.assertTrue(send_due(due + timedelta(days=day)))
                self.assertFalse(send_due(due + timedelta(days=day, minutes=20)))
                self.assertEqual(deliver.call_args.args[1:3], (preset["title"], preset["message"]))
                self.assertEqual(deliver.call_args.kwargs["attachment"], {
                    "destination": preset["destination"], "artwork_id": str(preset["artwork_id"]),
                })
        self.assertEqual(deliver.call_count, 21)
        self.assertEqual(self.client.get(self.endpoint).context["next_preset"]["number"], 2)
        self.assertRedirects(self.save(enabled="on", rotate_presets="on", rotation_start="20"), self.endpoint)
        self.assertEqual(self.client.get(self.endpoint).context["next_preset"]["number"], 20)
        self.assertFalse(send_due(due + timedelta(days=20, hours=1)))

    def test_owner_can_preview_and_save_a_fixed_preset_with_all_fields(self):
        preset = PRESET_SEQUENCE[5]
        page = self.client.get(self.endpoint)
        self.assertContains(page, "Use as fixed campaign", count=20)
        response = self.save(use_preset=preset["slug"], rotate_presets="on")
        item = DailyInspirationSchedule.objects.get()
        self.assertIsNone(item.artwork_id)
        self.assertEqual(response.context["selected_preset"], preset)
        form = response.context["form"]
        self.assertRedirects(self.save(**{
            name: form[name].value() for name in ("title", "message", "destination", "image_source", "selected_preset")
        }), self.endpoint)
        item.refresh_from_db()
        self.assertEqual((item.title, item.message, item.destination),
                         (preset["title"], preset["message"], preset["destination"]))
        self.assertFalse(item.rotate_presets)
        self.assertTrue(item.artwork_id)
        preview = self.client.get(f"/api/v1/daily-inspiration/artwork/{preset['artwork_id']}")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(bytes(item.artwork), b"".join(preview.streaming_content))

    def test_all_preset_images_fit_android_delivery_limits(self):
        for preset in PRESET_SEQUENCE:
            with self.subTest(preset=preset["slug"]):
                response = self.client.get(f"/api/v1/daily-inspiration/artwork/{preset['artwork_id']}")
                self.assertEqual(response["Content-Type"], "image/webp")
                data = b"".join(response.streaming_content)
                self.assertLessEqual(len(data), 300 * 1024)
                with Image.open(io.BytesIO(data)) as image:
                    self.assertEqual(image.format, "WEBP")
                    self.assertLessEqual(image.width, 1200)
                    self.assertLessEqual(image.height, 900)

    def test_upload_is_bounded_published_and_can_be_reused_then_removed(self):
        original = io.BytesIO()
        Image.new("RGB", (1700, 1000), (20, 50, 200)).save(original, format="PNG")
        upload = SimpleUploadedFile("preview.png", original.getvalue(), content_type="image/png")
        self.assertRedirects(self.save(image_source="upload", image_upload=upload, destination="tool_object_remove"), self.endpoint)
        item = DailyInspirationSchedule.objects.get()
        self.assertEqual(item.destination, "tool_object_remove")
        url = f"/api/v1/daily-inspiration/artwork/{item.artwork_id}"
        preview = self.client.get(url)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview["Content-Type"], "image/webp")
        self.assertLessEqual(len(preview.content), 300 * 1024)
        with Image.open(io.BytesIO(preview.content)) as image:
            self.assertEqual(image.format, "WEBP")
            self.assertLessEqual(image.width, 1200)
            self.assertLessEqual(image.height, 900)
        self.assertRedirects(self.save(image_source="upload"), self.endpoint)
        self.assertEqual(DailyInspirationSchedule.objects.get().artwork_id, item.artwork_id)
        self.assertRedirects(self.save(), self.endpoint)
        self.assertEqual(self.client.get(url).status_code, 404)

    @patch("studio.daily_inspiration.send_to_firebase", return_value=True)
    def test_template_preview_and_destination_fall_back_if_unpublished(self, deliver):
        filename = bundled_templates.catalogue()[0]["file"]
        rate = Rate.objects.create(slug="notification-image", title="Image", kind="image", enabled=True, unit_cost_paise=5)
        template = ShowcaseTemplate.objects.create(title="Movie Poster", category="Style", prompt="A movie poster",
            mode="create_image", rate=rate, poster_key=f"builtin:{filename}", published=True)
        self.assertRedirects(self.save(enabled="on", image_source="template", destination="template", template=template.pk), self.endpoint)
        item = DailyInspirationSchedule.objects.get()
        due = datetime(2026, 12, 20, 13, 30, tzinfo=timezone.utc)
        self.assertTrue(send_due(due))
        self.assertEqual(deliver.call_args.kwargs["attachment"], {
            "destination": "template", "template_id": str(template.pk), "artwork_id": str(item.artwork_id),
        })
        self.assertEqual(self.client.get(f"/api/v1/templates/{template.pk}").json()["template"]["title"], "Movie Poster")
        template.published = False
        template.save(update_fields=["published"])
        self.assertTrue(send_due(due + timedelta(days=1)))
        self.assertEqual(deliver.call_args.kwargs["attachment"], {"destination": "templates"})
        self.assertEqual(self.client.get(f"/api/v1/templates/{template.pk}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/daily-inspiration/artwork/{item.artwork_id}").status_code, 404)

    def test_invalid_or_missing_artwork_and_arbitrary_destinations_are_rejected(self):
        response = self.save(image_source="upload", image_upload=SimpleUploadedFile("bad.png", b"not an image"))
        self.assertIn("image_upload", response.context["form"].errors)
        response = self.save(destination="template")
        self.assertIn("template", response.context["form"].errors)
        response = self.save(destination="https://example.com/")
        self.assertIn("destination", response.context["form"].errors)


@override_settings(OWNER_USERNAME="owner")
class DailyInspirationRegistrationTests(TestCase):
    endpoint = "/api/v1/daily-inspiration/registration"

    def setUp(self):
        self.accounts = [
            Account.objects.create(google_sub=f"registered-{i}", email=f"registered-{i}@example.test")
            for i in range(3)
        ]
        self.android = APIClient()
        self.client.force_login(User.objects.create_superuser("owner", password="owner-test-password"))

    def report(self, identifier, account_index, revision, enabled):
        self.android.credentials(HTTP_AUTHORIZATION="Bearer " + issue_token(self.accounts[account_index]))
        return self.android.post(self.endpoint, {
            "installation_id": str(identifier), "enabled": enabled, "revision": revision,
        }, format="json")

    def test_count_deduplicates_accounts_and_excludes_disabled_old_and_inactive_reports(self):
        phone, tablet, stale, inactive = (uuid.uuid4() for _ in range(4))
        for installation, account_index in ((phone, 0), (tablet, 0), (stale, 1), (inactive, 2)):
            self.assertEqual(self.report(installation, account_index, 1, True).status_code, 200)
        DailyInspirationInstallation.objects.filter(pk=stale).update(
            last_reported_at=django_timezone.now() - timedelta(days=31),
        )
        Account.objects.filter(pk=self.accounts[2].pk).update(is_active=False)
        page = self.client.get("/owner/daily-inspiration/")
        self.assertEqual(page.context["opt_ins"], {"accounts": 1, "devices": 2})
        self.assertEqual(self.report(phone, 0, 2, False).status_code, 200)
        self.assertEqual(self.report(tablet, 0, 2, False).status_code, 200)
        self.assertEqual(self.client.get("/owner/daily-inspiration/").context["opt_ins"], {"accounts": 0, "devices": 0})

    def test_late_reports_cannot_reenable_or_reassign_installation(self):
        phone = uuid.uuid4()
        self.assertEqual(self.report(phone, 0, 1, True).status_code, 200)
        self.assertEqual(self.report(phone, 1, 3, False).status_code, 200)
        self.assertEqual(self.report(phone, 0, 2, True).status_code, 200)
        row = DailyInspirationInstallation.objects.get(pk=phone)
        self.assertEqual((row.account_id, row.enabled, row.revision), (str(self.accounts[1].pk), False, 3))
        self.assertEqual(DailyInspirationInstallation.objects.count(), 1)

    def test_anonymous_and_invalid_reports_do_not_create_rows(self):
        self.assertIn(self.android.post(self.endpoint, {}, format="json").status_code, (401, 403))
        self.assertEqual(self.report(uuid.uuid4(), 0, 1, "true").status_code, 400)
        self.assertEqual(self.report(uuid.uuid4(), 0, 0, True).status_code, 400)
        self.assertEqual(self.report("invalid", 0, 1, True).status_code, 400)
        self.assertFalse(DailyInspirationInstallation.objects.exists())
