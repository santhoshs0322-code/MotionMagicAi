from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import finance
from .models import Account, RefreshSession, WebSession, WebUserProfile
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

    def test_platform_comes_from_recorded_usage_without_guessing(self):
        web = self.account("web-only", "2026-12-03T08:00:00+00:00")
        android = self.account("android-only", "2026-12-03T08:00:00+00:00")
        both = self.account("both-platforms", "2026-12-03T08:00:00+00:00")
        self.account("unknown-platform", "2026-12-03T08:00:00+00:00")
        WebUserProfile.objects.create(account=web,registered_on_web=True)
        # A later browser visit records usage, but does not imply web signup.
        WebUserProfile.objects.create(account=both,registered_on_web=False)
        expiry = datetime(2026,12,4,tzinfo=dt_timezone.utc)+timedelta(days=90)
        for index,account in enumerate((android,both)):
            RefreshSession.objects.create(account=account,token_hash=str(index)*64,token_version=0,expires_at=expiry)
        result = registration_summary(finance.period({"start":"2026-12-03","end":"2026-12-03"}))
        self.assertEqual({row["name"]:row["platform"] for row in result["users"]},
            {"web-only":"Web","android-only":"Android","both-platforms":"Web + Android","unknown-platform":"Unknown"})
        self.assertEqual(result["total"],4)

    def test_legacy_web_session_is_platform_evidence(self):
        account = self.account("legacy-web", "2026-12-03T08:00:00+00:00")
        WebSession.objects.create(account=account,token_hash="w"*64,token_version=0,
            expires_at=datetime(2026,12,4,tzinfo=dt_timezone.utc))
        result = registration_summary(finance.period({"start":"2026-12-03","end":"2026-12-03"}))
        self.assertEqual(result["users"][0]["platform"],"Web")
