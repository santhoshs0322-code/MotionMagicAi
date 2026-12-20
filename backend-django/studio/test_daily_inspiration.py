from datetime import datetime, time, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase, override_settings

from .daily_inspiration import ScheduleForm, send_due
from .models import DailyInspirationSchedule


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
        form = ScheduleForm({"enabled": True, "send_time": "19:00", "title": "Daily title", "message": "Daily message"})
        self.assertFalse(form.is_valid())
        self.assertIn("enabled", form.errors)
        self.assertFalse(send_due(self.due))
        deliver.assert_not_called()
