from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django import forms
from django.conf import settings
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from .models import DailyInspirationSchedule
from .owner import owner_only


TOPIC = "motionmagic_daily_inspiration_v1"
INDIA_TIME = ZoneInfo("Asia/Kolkata")


def configured():
    return bool(settings.FCM_PROJECT_ID and settings.FCM_CREDENTIALS_FILE)


def send_to_firebase(date, title, message, ttl):
    credentials = service_account.Credentials.from_service_account_file(
        settings.FCM_CREDENTIALS_FILE,
        scopes=["https://www.googleapis.com/auth/firebase.messaging"],
    )
    url = f"https://fcm.googleapis.com/v1/projects/{settings.FCM_PROJECT_ID}/messages:send"
    with AuthorizedSession(credentials, refresh_timeout=8) as session:
        response = session.post(url, json={"message": {
            "topic": TOPIC,
            "data": {"type": "daily_inspiration", "date": date.isoformat(), "title": title, "body": message},
            "android": {"ttl": f"{ttl}s", "priority": "normal", "collapse_key": TOPIC},
        }}, timeout=8, max_allowed_time=16)
    return response.ok


def send_due(now=None):
    """Claim the local date before delivery so concurrent workers and restarts cannot resend it."""
    if not configured():
        return False
    local = (now or timezone.now()).astimezone(INDIA_TIME)
    day = local.date()
    due = DailyInspirationSchedule.objects.filter(pk=1, enabled=True, send_time__lte=local.time())
    with transaction.atomic():
        current = due.select_for_update().first()
        if current is None or (current.last_attempt_on and current.last_attempt_on >= day):
            return False
        current.last_attempt_on = day
        current.last_status = "sending"
        current.save(update_fields=["last_attempt_on", "last_status"])
    tomorrow = datetime.combine(day + timedelta(days=1), time.min, INDIA_TIME)
    ttl = max(0, int((tomorrow - local).total_seconds()))
    try:
        sent = send_to_firebase(day, current.title, current.message, ttl)
    except Exception:
        # An interrupted HTTP request may have reached FCM. Keep the claim for this date.
        sent = False
    DailyInspirationSchedule.objects.filter(pk=1, last_attempt_on=day).update(
        last_status="sent" if sent else "failed",
    )
    return sent


class ScheduleForm(forms.ModelForm):
    send_time = forms.TimeField(input_formats=["%H:%M"], widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
                                label="Send time in India (IST)")

    class Meta:
        model = DailyInspirationSchedule
        fields = ["enabled", "send_time", "title", "message"]

    def clean_enabled(self):
        enabled = self.cleaned_data["enabled"]
        if enabled and not configured():
            raise forms.ValidationError("Configure Firebase server credentials before enabling delivery.")
        return enabled


@owner_only
@require_http_methods(["GET", "POST"])
def schedule(request):
    current, _ = DailyInspirationSchedule.objects.get_or_create(pk=1)
    if request.method == "POST":
        form = ScheduleForm(request.POST, instance=current)
        if form.is_valid():
            # Saving the schedule must not overwrite a worker's newly claimed send date.
            form.save(commit=False).save(update_fields=["enabled", "send_time", "title", "message"])
            return redirect("owner-daily-inspiration")
    else:
        form = ScheduleForm(instance=current)
    return render(request, "owner/daily_inspiration.html", {"form": form, "schedule": current, "configured": configured()})
