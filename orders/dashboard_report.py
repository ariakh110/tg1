from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from customers.models import CrmFollowUp, CrmTask, CustomerActivity
from sales.models import StoreOrder, StoreOrderStatus

from .models import OrderRequest, OrderRequestStatus, OrderRequestType


def _daily_counts(queryset, field, start, end, zone):
    # داده‌ها در پایگاه داده بر اساس روز تهران گروه‌بندی می‌شوند.
    return {
        row["day"]: row["total"]
        for row in queryset.filter(**{f"{field}__gte": start, f"{field}__lt": end})
        .annotate(day=TruncDate(field, tzinfo=zone))
        .values("day")
        .annotate(total=Count("pk"))
        .order_by("day")
    }


def _follow_up_counts(now):
    # مرز روز باید با دسته‌بندی صف فروش یکی باشد.
    local = timezone.localtime(now)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    sources = (
        (CrmTask.objects.filter(status=CrmTask.STATUS_OPEN), "due_at"),
        (CrmFollowUp.objects.filter(status=CrmFollowUp.STATUS_PENDING), "due_at"),
        (
            CustomerActivity.objects.filter(follow_up_done=False, crm_follow_up__isnull=True),
            "follow_up_at",
        ),
    )
    totals = {"overdue": 0, "today": 0}
    for queryset, field in sources:
        counts = queryset.filter(**{f"{field}__lt": end}).aggregate(
            overdue=Count("pk", filter=Q(**{f"{field}__lt": start})),
            today=Count("pk", filter=Q(**{f"{field}__gte": start})),
        )
        for key in totals:
            totals[key] += counts[key]
    return totals


def build_overview(now):
    """گزارش مدیر را با شمارش‌های تجمیعی و بدون بارگذاری پرونده‌ها می‌سازد."""
    zone = ZoneInfo("Asia/Tehran")
    today = timezone.localtime(now, zone).date()
    first_day = today - timedelta(days=29)
    start = datetime.combine(first_day, time.min, tzinfo=zone)
    requests = OrderRequest.all_objects
    orders = StoreOrder.objects.exclude(status=StoreOrderStatus.DRAFT)
    buy = _daily_counts(requests.filter(type=OrderRequestType.BUY), "created_at", start, now, zone)
    sell = _daily_counts(requests.filter(type=OrderRequestType.SELL), "created_at", start, now, zone)
    direct = _daily_counts(orders, "submitted_at", start, now, zone)
    days = [first_day + timedelta(days=index) for index in range(30)]
    return {
        "as_of": now.isoformat(),
        "days": [
            {
                "date": day.isoformat(),
                "buy": buy.get(day, 0),
                "sell": sell.get(day, 0),
                "direct": direct.get(day, 0),
            }
            for day in days
        ],
        "queue": {
            **_follow_up_counts(now),
            "warehouse": requests.filter(
                type=OrderRequestType.SELL, status=OrderRequestStatus.PENDING_WAREHOUSE, is_active=True,
            ).count(),
            "quotes": orders.filter(status=StoreOrderStatus.QUOTE_REQUESTED).count(),
        },
    }
