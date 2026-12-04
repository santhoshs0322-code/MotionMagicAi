from datetime import datetime, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import finance
from .models import Account
from .registration_metrics import registration_summary


@override_settings(OWNER_USERNAME="registration-owner")
class RegistrationMetricsTests(TestCase):
    def account(self, name, timestamp):
        account = Account.objects.create(google_sub=name, email=name+"@example.test", name=name)
        Account.objects.filter(pk=account.pk).update(created_at=datetime.fromisoformat(timestamp))
        return account

    def test_india_midnight_boundaries_zero_days_and_newest_first(self):
        self.account("before-midnight", "2026-12-02T18:29:59+00:00")
        self.account("at-midnight", "2026-12-02T18:30:00+00:00")
        self.account("end-of-day", "2026-12-03T18:29:59+00:00")
        self.account("before-range", "2026-12-01T18:29:59+00:00")
        self.account("after-range", "2026-12-04T18:30:00+00:00")
        filters = finance.period({"start":"2026-12-02", "end":"2026-12-04"})
        with patch("studio.registration_metrics.timezone.now", return_value=datetime(2026,12,3,10,tzinfo=dt_timezone.utc)):
            result = registration_summary(filters)
        self.assertEqual([(str(row["day"]),row["new_users"]) for row in result["rows"]],
                         [("2026-12-04",0),("2026-12-03",2),("2026-12-02",1)])
        self.assertEqual(result["total"],3)
        self.assertEqual(result["today_count"],2)

    def test_user_filter_and_inactive_historical_registration(self):
        account = self.account("selected", "2026-12-03T08:00:00+00:00")
        self.account("other", "2026-12-03T08:00:00+00:00")
        Account.objects.filter(pk=account.pk).update(is_active=False)
        result = registration_summary(finance.period({"start":"2026-12-03","end":"2026-12-03","user":str(account.pk)}))
        self.assertEqual(result["total"],1)
        self.assertEqual(result["rows"][0]["new_users"],1)
        self.assertEqual([row["pk"] for row in result["users"]],[str(account.pk)])

    def test_details_paginate_with_stable_order_and_keep_summary_totals(self):
        Account.objects.bulk_create([Account(id=f"registration-{index:03d}", google_sub=f"registration-{index}",
            email=f"user{index}@example.test", name=f"User {index}") for index in range(55)])
        Account.objects.update(created_at=datetime(2026,12,3,8,tzinfo=dt_timezone.utc))
        filters = finance.period({"start":"2026-12-03","end":"2026-12-03"})
        first = registration_summary(filters)
        second = registration_summary(filters,2)
        self.assertEqual(first["total"],55)
        self.assertEqual(second["total"],55)
        self.assertEqual(len(first["users"]),50)
        self.assertEqual(len(second["users"]),5)
        self.assertEqual(first["users"][0]["pk"],"registration-054")
        self.assertEqual(second["users"][0]["pk"],"registration-004")
        self.assertFalse({row["pk"] for row in first["users"]} & {row["pk"] for row in second["users"]})
        self.assertEqual(registration_summary(filters,"invalid")["users"].number,1)

    def test_dashboard_is_owner_only_and_uses_registration_date(self):
        self.account("registered", "2026-12-03T08:00:00+00:00")
        url = "/owner/?start=2026-12-02&end=2026-12-03"
        self.assertEqual(self.client.get(url).status_code,302)
        staff = get_user_model().objects.create_user(username="staff",is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code,403)
        owner = get_user_model().objects.create_superuser(username="registration-owner",password="test-owner-password")
        self.client.force_login(owner)
        response = self.client.get(url)
        self.assertEqual(response.status_code,200)
        self.assertContains(response,"Daily new users")
        self.assertContains(response,"newest first")
        self.assertContains(response,"registered@example.test")
        self.assertContains(response,"01:30:00 PM")
        self.assertEqual(response.context["registrations"]["total"],1)
        self.assertLess(response.content.index(b"03 Dec 2026"),response.content.index(b"02 Dec 2026"))
        self.assertIn("no-store",response["Cache-Control"])
