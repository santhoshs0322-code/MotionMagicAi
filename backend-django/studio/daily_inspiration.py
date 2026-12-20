from datetime import datetime, time, timedelta
import io
import uuid
from zoneinfo import ZoneInfo

from botocore.exceptions import BotoCoreError, ClientError
from django import forms
from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from . import banner_media, bundled_templates, showcase, storage
from .models import DailyInspirationInstallation, DailyInspirationSchedule, ShowcaseTemplate
from .owner import owner_only


TOPIC = "motionmagic_daily_inspiration_v1"
INDIA_TIME = ZoneInfo("Asia/Kolkata")
RECENT_REPORT_DAYS = 30


def configured():
    return bool(settings.FCM_PROJECT_ID and settings.FCM_CREDENTIALS_FILE)


def send_to_firebase(date, title, message, ttl, *, attachment=None):
    credentials = service_account.Credentials.from_service_account_file(
        settings.FCM_CREDENTIALS_FILE,
        scopes=["https://www.googleapis.com/auth/firebase.messaging"],
    )
    url = f"https://fcm.googleapis.com/v1/projects/{settings.FCM_PROJECT_ID}/messages:send"
    with AuthorizedSession(credentials, refresh_timeout=8) as session:
        response = session.post(url, json={"message": {
            "topic": TOPIC,
            "data": {"type": "daily_inspiration", "date": date.isoformat(), "title": title, "body": message,
                     **(attachment or {})},
            "android": {"ttl": f"{ttl}s", "priority": "normal", "collapse_key": TOPIC},
        }}, timeout=8, max_allowed_time=16)
    return response.ok


def delivery_attachment(schedule):
    template_ready = bool(schedule.template_id and showcase.published_templates().filter(pk=schedule.template_id).exists())
    values = {"destination": schedule.destination}
    if schedule.destination == "template":
        if template_ready:
            values["template_id"] = str(schedule.template_id)
        else:
            values["destination"] = "templates"
    if schedule.artwork_id and (schedule.image_source == "upload" or (schedule.image_source == "template" and template_ready)):
        values["artwork_id"] = str(schedule.artwork_id)
    return values


def send_due(now=None):
    """Claim the local date before delivery so concurrent workers and restarts cannot resend it."""
    if not configured():
        return False
    local = (now or timezone.now()).astimezone(INDIA_TIME)
    day = local.date()
    due = DailyInspirationSchedule.objects.defer("artwork").filter(pk=1, enabled=True, send_time__lte=local.time())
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
        sent = send_to_firebase(day, current.title, current.message, ttl, attachment=delivery_attachment(current))
    except Exception:
        # An interrupted HTTP request may have reached FCM. Keep the claim for this date.
        sent = False
    DailyInspirationSchedule.objects.filter(pk=1, last_attempt_on=day).update(
        last_status="sent" if sent else "failed",
    )
    return sent


def template_image(template):
    key = template.poster_key
    if key.startswith("builtin:"):
        entry = bundled_templates.poster(key)
        if not entry:
            raise forms.ValidationError("The selected template has no available preview image.")
        with bundled_templates.artwork_path(entry["file"]).open("rb") as source:
            return source.read(banner_media.MAX_UPLOAD + 1)
    if not key.startswith(f"catalog/templates/{template.pk}/poster/") or ".." in key:
        raise forms.ValidationError("The selected template has no available preview image.")
    response = storage.client().get_object(Bucket=settings.S3_BUCKET, Key=key)
    with response["Body"] as source:
        return source.read(banner_media.MAX_UPLOAD + 1)


class NotificationTemplateChoice(forms.ModelChoiceField):
    def label_from_instance(self, template):
        return f"{template.category} / {template.title}"


class ScheduleForm(forms.ModelForm):
    send_time = forms.TimeField(input_formats=["%H:%M"], widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
                                label="Send time in India (IST)")
    template = NotificationTemplateChoice(queryset=ShowcaseTemplate.objects.none(), required=False)
    image_upload = forms.FileField(required=False, label="Notification image upload",
        help_text="JPG, PNG or WebP up to 5 MB. The image is resized for Android. Use artwork intended for all subscribers.",
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))

    class Meta:
        model = DailyInspirationSchedule
        fields = ["enabled", "send_time", "title", "message", "destination", "template", "image_source",
                  "image_upload", "offer_enabled"]
        labels = {"enabled": "Send daily notifications", "offer_enabled": "Show the Android opt-in prompt",
                  "destination": "Open on tap", "image_source": "Notification image"}
        help_texts = {
            "offer_enabled": "Ask once after a successful creation. This controls the popup. Existing subscribers can still receive scheduled messages.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["template"].queryset = showcase.published_templates().order_by("category", "title", "id")
        self.can_keep_upload = self.instance.image_source == "upload" and self.instance.artwork_id is not None
        self.replace_artwork = False
        self.image_data = None

    def clean(self):
        data = super().clean()
        choice, template, upload = data.get("image_source"), data.get("template"), data.get("image_upload")
        if (choice == "template" or data.get("destination") == "template") and template is None:
            if "template" not in self.errors:
                self.add_error("template", "Select a published template for the destination or image.")
            return data
        if upload and choice != "upload":
            self.add_error("image_upload", "Choose Upload an image to attach this file.")
            return data
        if choice == "upload" and not upload and not self.can_keep_upload:
            self.add_error("image_upload", "Choose an image to upload.")
            return data
        if choice == "none":
            self.replace_artwork = True
        elif upload or choice == "template":
            try:
                file = upload if upload else io.BytesIO(template_image(template))
                self.image_data = banner_media.optimize_banner(file, max_dimensions=(1200, 900)).read()
                self.replace_artwork = True
            except forms.ValidationError as error:
                self.add_error("image_upload" if upload else "template", error)
            except (BotoCoreError, ClientError, OSError, ValueError):
                self.add_error("template", "The selected preview could not be loaded. Try again or upload an image.")
        return data

    def clean_enabled(self):
        enabled = self.cleaned_data["enabled"]
        if enabled and not configured():
            raise forms.ValidationError("Configure Firebase server credentials before enabling delivery.")
        return enabled


@owner_only
@require_http_methods(["GET", "POST"])
def schedule(request):
    current, _ = DailyInspirationSchedule.objects.defer("artwork").get_or_create(pk=1)
    if request.method == "POST":
        form = ScheduleForm(request.POST, request.FILES, instance=current)
        if form.is_valid():
            # Saving the schedule must not overwrite a worker's newly claimed send date.
            updated = form.save(commit=False)
            fields = [f for f in ScheduleForm.Meta.fields if f != "image_upload"]
            if form.replace_artwork:
                updated.artwork = form.image_data
                updated.artwork_id = uuid.uuid4() if form.image_data else None
                fields += ["artwork", "artwork_id"]
            updated.save(update_fields=fields)
            return redirect("owner-daily-inspiration")
    else:
        form = ScheduleForm(instance=current)
    opt_ins = DailyInspirationInstallation.objects.filter(
        enabled=True, last_reported_at__gte=timezone.now() - timedelta(days=RECENT_REPORT_DAYS),
        account__is_active=True, account__deleted_at__isnull=True,
    ).aggregate(accounts=Count("account_id", distinct=True), devices=Count("id"))
    return render(request, "owner/daily_inspiration.html", {
        "form": form, "schedule": current, "configured": configured(),
        "opt_ins": opt_ins, "report_days": RECENT_REPORT_DAYS,
    })


@require_http_methods(["GET", "HEAD"])
def artwork(request, identifier):
    row = DailyInspirationSchedule.objects.filter(pk=1, artwork_id=identifier).values(
        "artwork", "image_source", "template_id",
    ).first()
    if not row or not row["artwork"] or row["image_source"] not in ("upload", "template"):
        raise Http404()
    if row["image_source"] == "template" and not showcase.published_templates().filter(pk=row["template_id"]).exists():
        raise Http404()
    response = HttpResponse(bytes(row["artwork"]), content_type="image/webp")
    response["Cache-Control"] = "public, max-age=300"
    return response
