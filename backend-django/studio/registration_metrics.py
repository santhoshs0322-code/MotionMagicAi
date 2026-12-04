"""New accounts across Android and web, grouped by their India registration date."""
from datetime import datetime, time, timedelta

from django.core.paginator import Paginator
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .finance import INDIA
from .models import Account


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
    users = Paginator(period.order_by("-created_at", "-pk").values("pk", "name", "email", "created_at"), 50).get_page(page)
    return {
        "rows": rows,
        "total": sum(counts.values()),
        "today": today,
        "today_count": accounts.filter(created_at__gte=today_start, created_at__lt=today_start + timedelta(days=1)).count(),
        "users": users,
    }
