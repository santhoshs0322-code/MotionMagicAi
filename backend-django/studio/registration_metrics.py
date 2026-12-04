"""New accounts across Android and web, grouped by their India registration date."""
from datetime import datetime, time, timedelta

from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef
from django.db.models.functions import TruncDate
from django.utils import timezone

from .finance import INDIA
from .models import Account, RefreshSession, WebSession, WebUserProfile


def registration_summary(filters, page=1):
    accounts = Account.objects.all()
    if filters["user"]:
        accounts = accounts.filter(pk=filters["user"])
    period = accounts.filter(created_at__gte=filters["from"], created_at__lt=filters["until"])
    grouped = period.annotate(day=TruncDate("created_at", tzinfo=INDIA)).values("day").annotate(new_users=Count("pk")).order_by("-day")
    counts = {row["day"]: row["new_users"] for row in grouped}
    days = (filters["end"] - filters["start"]).days + 1
    rows = [{"day": day, "new_users": counts.get(day, 0)} for offset in range(days)
            for day in [filters["end"] - timedelta(days=offset)]]
    today = timezone.now().astimezone(INDIA).date()
    today_start = datetime.combine(today, time.min, INDIA)
    details = period.annotate(
        used_web_profile=Exists(WebUserProfile.objects.filter(account_id=OuterRef("pk"))),
        used_web_session=Exists(WebSession.objects.filter(account_id=OuterRef("pk"))),
        used_android=Exists(RefreshSession.objects.filter(account_id=OuterRef("pk"))),
    ).order_by("-created_at", "-pk").values("pk", "name", "email", "created_at", "used_web_profile", "used_web_session", "used_android")
    users = Paginator(details, 50).get_page(page)
    users.object_list = list(users.object_list)
    for person in users.object_list:
        web = any((person.pop("used_web_profile"), person.pop("used_web_session")))
        android = person.pop("used_android")
        person["platform"] = "Web + Android" if web and android else "Web" if web else "Android" if android else "Unknown"
    return {
        "rows": rows,
        "total": sum(counts.values()),
        "today": today,
        "today_count": accounts.filter(created_at__gte=today_start, created_at__lt=today_start + timedelta(days=1)).count(),
        "users": users,
    }
