"""تقویم شمسی و گزارش کارهای مجاز CRM با منبع مشترک وب و موبایل."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import jdatetime
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import RoleCode, SCOPED_CRM_ROLES
from .access import customer_scope, effective_mobile_role
from .mobile_api import MobileRoleAPIView
from .models import (
    CrmFollowUp, CrmOpportunity, CrmTask, CustomerActivity, PerformanceCredit, PerformanceGoal,
    PerformanceReschedule, PerformanceReview,
)

TEHRAN = ZoneInfo("Asia/Tehran")
DAY = timedelta(days=1)
PERIODS = ("day", "week", "season")
CALENDAR_TASK = "performance_calendar"
WORK = {
    "task": (CrmTask, "due_at", "owner", Q(status=CrmTask.STATUS_OPEN)),
    "follow_up": (CrmFollowUp, "due_at", "owner", Q(status=CrmFollowUp.STATUS_PENDING)),
    "legacy": (CustomerActivity, "follow_up_at", "created_by", Q(follow_up_done=False, crm_follow_up__isnull=True)),
}


def period_bounds(day, period):
    """بازهٔ نیمه‌باز تقویم تهران. هفته از شنبه و فصل از ماه شمسی آغاز می‌شود."""
    if period == "day":
        return day, day + DAY
    if period == "week":
        start = day - timedelta(days=(day.weekday() + 2) % 7)
        return start, start + timedelta(days=7)
    jalali = jdatetime.date.fromgregorian(date=day)
    month = 1 + (jalali.month - 1) // 3 * 3
    year = jalali.year
    end = jdatetime.date(year + (month == 10), (month + 2) % 12 + 1, 1)
    return jdatetime.date(year, month, 1).togregorian(), end.togregorian()


MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
WEEKDAYS = ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def persian_label(day):
    jalali = jdatetime.date.fromgregorian(date=day)
    return f"{WEEKDAYS[day.weekday()]} {jalali.day} {MONTHS[jalali.month - 1]} {jalali.year}".translate(PERSIAN_DIGITS)


def midnight(day):
    return datetime.combine(day, time.min, tzinfo=TEHRAN)


def bounded_date():
    return serializers.DateField(validators=[_validate_date])


def _validate_date(day):
    if not date(2000, 1, 1) <= day <= date(2099, 12, 31):
        raise ValidationError("تاریخ خارج از محدودهٔ تقویم است.")


def open_items(user, role, kind):
    model, due_field, owner_field, condition = WORK[kind]
    items = model.objects.filter(condition, **{f"{due_field}__isnull": False})
    if role != RoleCode.ADMIN:
        items = items.filter(**{owner_field: user}).filter(
            Q(customer__isnull=True) | Q(customer__in=customer_scope(user, role)),
        )
    return items


def _work_row(item, kind, due_field, owner_field):
    due_at = getattr(item, due_field)
    local_due = due_at.astimezone(TEHRAN)
    owner = getattr(item, owner_field)
    return {
        "id": item.pk,
        "kind": kind,
        "title": (item.follow_up_note or "پیگیری مشتری") if kind == "legacy" else item.title,
        "day": local_due.date(),
        "day_label": persian_label(local_due.date()),
        "time_label": local_due.strftime("%H:%M").translate(PERSIAN_DIGITS),
        "due_at": due_at,
        "customer": item.customer.name if item.customer else "",
        "owner": _display_name(owner) if owner else "",
        "description": item.description if kind == "task" and item.trigger == CALENDAR_TASK else "",
    }


def _display_name(user):
    return user.get_full_name().strip() or user.get_username()


def _counts(start, end):
    return dict(PerformanceCredit.objects.filter(
        occurred_at__gte=midnight(start), occurred_at__lt=midnight(end),
    ).order_by().values("owner_id").annotate(total=Count("pk")).values_list("owner_id", "total"))


def _opportunities_in_scope(user, role):
    opportunities = CrmOpportunity.objects.filter(is_active=True)
    if role != RoleCode.ADMIN:
        opportunities = opportunities.filter(owner=user).filter(
            Q(customer__isnull=True) | Q(customer__in=customer_scope(user, role)),
        )
    return opportunities


def _opportunity_counts(opportunities, start, end):
    created = Q(created_at__gte=start, created_at__lt=end)
    closed = Q(closed_at__gte=start, closed_at__lt=end, stage__in=CrmOpportunity.CLOSED_STAGES)
    return opportunities.filter(created | closed).aggregate(
        new_opportunities=Count("pk", filter=created),
        won=Count("pk", filter=closed & Q(stage=CrmOpportunity.STAGE_WON)),
        closed=Count("pk", filter=closed),
    )


def _period_kpis(credits, opportunities, start, end):
    """کارهای نتیجه‌دار، فرصت‌های جدید و نرخ برد را برای یک بازه حساب می‌کند."""
    stats = _opportunity_counts(opportunities, start, end)
    return {
        **stats,
        "completed": credits.filter(occurred_at__gte=start, occurred_at__lt=end).count(),
        "win_rate": round(stats["won"] / stats["closed"], 4) if stats["closed"] else None,
    }


def _calendar_kpis(user, role, period, start_day, end_day, now):
    """شاخص‌ها را در دامنهٔ مجاز حساب و در دورهٔ جاری با زمان هم‌گذشته مقایسه می‌کند."""
    credits = PerformanceCredit.objects.all()
    opportunities = _opportunities_in_scope(user, role)
    if role != RoleCode.ADMIN:
        credits = credits.filter(owner=user)
    start, end = midnight(start_day), midnight(end_day)
    if now < start:
        return {
            "current": {"completed": 0, "new_opportunities": 0, "won": 0, "closed": 0, "win_rate": None},
            "previous": None,
            "comparison": None,
        }

    previous_start_day, _ = period_bounds(start_day - DAY, period)
    previous_start = midnight(previous_start_day)
    # کران بالا انحصاری است. رکورد ثبت‌شده در لحظهٔ خواندن هم در آمار جاری حساب می‌شود.
    cutoff = min(end, now + timedelta(microseconds=1))
    partial = cutoff < end
    previous_end = min(start, previous_start + (cutoff - start)) if partial else start
    return {
        "current": _period_kpis(credits, opportunities, start, cutoff),
        "previous": _period_kpis(credits, opportunities, previous_start, previous_end),
        "comparison": "elapsed" if partial else "full",
    }


def _working_days(start, end):
    """تعداد روزهای کاری در بازهٔ نیمه‌باز با تعطیلی جمعه."""
    return sum((start + index * DAY).weekday() != 4 for index in range((end - start).days))


def _goal_pace(target, actual, start, end, today):
    """پیشرفت تا شروع امروز و سهم پیشنهادی روزهای کاری باقی‌مانده را حساب می‌کند."""
    cut = min(max(today, start), end)
    elapsed = _working_days(start, cut)
    days_left = _working_days(cut, end)
    working_days = elapsed + days_left
    expected = target * elapsed // working_days if working_days else 0
    remaining = max(target - actual, 0)
    if not remaining:
        status = "reached"
    elif today < start:
        status = "upcoming"
    elif today >= end:
        status = "closed"
    else:
        status = "behind" if actual < expected else "on_track"
    return {
        "status": status,
        "gap": max(expected - actual, 0),
        "days_left": days_left,
        "daily_target": (remaining + days_left - 1) // days_left if days_left else None,
    }


def _goal_counts(goals, start, end, now):
    """مقدار هر شاخص را یک‌بار برای هر مسئول از همان داده‌های گزارش محاسبه می‌کند."""
    work = _counts(start, end)
    owners = {goal.owner_id: goal.owner for goal in goals
              if goal.metric != PerformanceGoal.Metric.COMPLETED and not goal.approved_at}
    cutoff = min(midnight(end), now + timedelta(microseconds=1))
    opportunities = {}
    for owner_id, owner in owners.items():
        role = effective_mobile_role(owner) if owner_id else RoleCode.ADMIN
        if role is not None and cutoff > midnight(start):
            source = _opportunities_in_scope(owner, role)
            if owner_id:
                source = source.filter(owner_id=owner_id)
            opportunities[owner_id] = _opportunity_counts(source, midnight(start), cutoff)
    return work, opportunities


def _goal_data(goal, counts, *, today=None):
    work, opportunities = counts
    if goal.metric == PerformanceGoal.Metric.COMPLETED:
        actual = work.get(goal.owner_id, 0) if goal.owner_id else sum(work.values())
    else:
        actual = opportunities.get(goal.owner_id, {}).get(goal.metric, 0)
    data = {
        "id": goal.pk, "title": goal.title, "target": goal.target, "owner_id": goal.owner_id,
        "owner": _display_name(goal.owner) if goal.owner else "تیم فروش", "reward": goal.reward,
        "metric": goal.metric, "metric_label": goal.get_metric_display(),
        "actual": goal.approved_count if goal.approved_at else actual,
        "reward_status": "approved" if goal.approved_at else "ready" if goal.reward and actual >= goal.target else "pending",
    }
    if today is not None:
        start, end = period_bounds(goal.starts_on, goal.period)
        data["pace"] = _goal_pace(goal.target, data["actual"], start, end, today)
    return data


def _staff(manager):
    return get_user_model().objects.filter(is_active=True).filter(
        Q(pk=manager.pk) | Q(roles__role__in=SCOPED_CRM_ROLES, roles__is_active=True),
    ).distinct()


class _CalendarQuery(serializers.Serializer):
    day = bounded_date()
    view = serializers.ChoiceField(choices=PERIODS)


class PerformanceCalendarView(MobileRoleAPIView):
    def get(self, request):
        now = timezone.localtime(timezone=TEHRAN)
        today = now.date()
        payload = _CalendarQuery(data={
            "day": request.query_params.get("day", today.isoformat()),
            "view": request.query_params.get("view", "day"),
        })
        payload.is_valid(raise_exception=True)
        day, period = (payload.validated_data[key] for key in ("day", "view"))
        start, end = period_bounds(day, period)
        week_start, week_end = period_bounds(day, "week")
        goal_period = "week" if period == "day" else period
        goal_start, goal_end = period_bounds(day, goal_period)
        manager = self.role_code == RoleCode.ADMIN
        goals = PerformanceGoal.objects.filter(period=goal_period, starts_on=goal_start).select_related("owner")
        if not manager:
            goals = goals.filter(owner=request.user)
        goals = list(goals.order_by("owner_id", "pk"))
        counts = _goal_counts(goals, goal_start, goal_end, now)
        work_counts, _ = counts
        rows, overdue, overdue_count = [], [], 0
        days = {week_start + i * DAY: 0 for i in range(7)}
        if period != "season":
            for kind, (_, field, owner, _) in WORK.items():
                source = open_items(request.user, self.role_code, kind)
                dated = source.filter(**{f"{field}__gte": midnight(week_start), f"{field}__lt": midnight(week_end)})
                for due_at in dated.order_by().values_list(field, flat=True).iterator():
                    days[due_at.astimezone(TEHRAN).date()] += 1
                included = source.filter(**{f"{field}__gte": midnight(start), f"{field}__lt": midnight(end)})
                late = source.filter(**{f"{field}__lt": midnight(today)})
                overdue_count += late.count()
                fields = ("customer", owner)
                rows.extend(_work_row(row, kind, field, owner) for row in included.select_related(*fields).order_by(field, "pk")[:100])
                overdue.extend(_work_row(row, kind, field, owner) for row in late.select_related(*fields).order_by(field, "pk")[:30])
        review = PerformanceReview.objects.filter(owner=request.user, starts_on=week_start).values(
            "win", "blocker", "next_action",
        ).first()
        rows = sorted(rows, key=lambda row: row["due_at"])[:100]
        overdue = sorted(overdue, key=lambda row: row["due_at"])[:30]
        priority = overdue or rows
        return Response({
            "today": today, "day": day, "view": period, "starts_on": start, "ends_on": end - DAY,
            "previous": start - DAY, "next": end, "manager": manager,
            "viewer_id": request.user.pk,
            "day_label": persian_label(day), "start_label": persian_label(start),
            "end_label": persian_label(end - DAY),
            "move_days": [{"day": today + i * DAY, "label": persian_label(today + i * DAY)} for i in range(15)],
            "week": [{"day": key, "label": persian_label(key), "open": count} for key, count in days.items()] if period != "season" else [],
            "goals": [_goal_data(goal, counts, today=today) for goal in goals],
            "goal_metrics": [{"value": code, "label": label} for code, label in PerformanceGoal.Metric.choices],
            "assignees": [{"id": user.pk, "name": _display_name(user)} for user in _staff(request.user).order_by("username")] if manager else [],
            "items": rows, "overdue": overdue, "overdue_count": overdue_count,
            "suggested_work": priority[0] if priority and period == "day" and day == today else None,
            "completed": sum(work_counts.values()) if manager else work_counts.get(request.user.pk, 0),
            "kpis": _calendar_kpis(request.user, self.role_code, period, start, end, now),
            "review": review, "week_start": week_start,
        }, headers={"Cache-Control": "private, no-store"})


class _GoalForm(serializers.Serializer):
    day = bounded_date()
    period = serializers.ChoiceField(choices=("week", "season"))
    owner_id = serializers.IntegerField(min_value=1, allow_null=True)
    metric = serializers.ChoiceField(choices=PerformanceGoal.Metric.choices, default=PerformanceGoal.Metric.COMPLETED)
    title = serializers.CharField(max_length=120)
    target = serializers.IntegerField(min_value=1, max_value=100000)
    reward = serializers.CharField(max_length=160, allow_blank=True, required=False, default="")


class PerformanceGoalView(MobileRoleAPIView):
    @transaction.atomic
    def put(self, request):
        return self._write(request, create_only=False)

    @transaction.atomic
    def post(self, request):
        return self._write(request, create_only=True)

    def _write(self, request, *, create_only):
        if self.role_code != RoleCode.ADMIN:
            raise PermissionDenied()
        payload = _GoalForm(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        starts, end = period_bounds(data.pop("day"), data["period"])
        owner_id = data.pop("owner_id")
        if end <= timezone.localdate(timezone=TEHRAN):
            raise ValidationError("دورهٔ تمام‌شده قابل تغییر نیست.")
        if owner_id is not None:
            get_object_or_404(_staff(request.user), pk=owner_id)
        period = data.pop("period")
        metric = data.pop("metric")
        goal, created = PerformanceGoal.objects.select_for_update().get_or_create(
            owner_id=owner_id, period=period, starts_on=starts, metric=metric, defaults=data,
        )
        if create_only and not created:
            return Response(
                {"detail": "برای این مسئول و شاخص از قبل هدف ثبت شده است. همان کارت را ویرایش کنید."},
                status=status.HTTP_409_CONFLICT,
            )
        if goal.approved_at:
            raise ValidationError("هدف دارای پاداش تأییدشده قابل تغییر نیست.")
        if not created and any(getattr(goal, key) != value for key, value in data.items()):
            goal.revisions.append({
                "actor": request.user.pk, "at": timezone.now().isoformat(),
                **{key: getattr(goal, key) for key in data},
            })
            for key, value in data.items():
                setattr(goal, key, value)
            goal.save(update_fields=[*data, "revisions"])
        return Response(
            _goal_data(goal, _goal_counts([goal], starts, end, timezone.now())),
            status=status.HTTP_201_CREATED if create_only else status.HTTP_200_OK,
        )


class ApprovePerformanceRewardView(MobileRoleAPIView):
    @transaction.atomic
    def post(self, request, pk):
        if self.role_code != RoleCode.ADMIN:
            raise PermissionDenied()
        goal = get_object_or_404(PerformanceGoal.objects.select_for_update(), pk=pk)
        start, end = period_bounds(goal.starts_on, goal.period)
        counts = _goal_counts([goal], start, end, timezone.now())
        data = _goal_data(goal, counts)
        if goal.approved_at:
            return Response(data)
        if data["reward_status"] != "ready":
            raise ValidationError("شرایط تأیید پاداش هنوز فراهم نیست.")
        goal.approved_at = timezone.now()
        goal.approved_by = request.user
        goal.approved_count = data["actual"]
        goal.save(update_fields=["approved_at", "approved_by", "approved_count"])
        return Response(_goal_data(goal, counts))


class _ReviewForm(serializers.Serializer):
    day = bounded_date()
    win = serializers.CharField(max_length=1200, allow_blank=True, required=False, default="")
    blocker = serializers.CharField(max_length=1200, allow_blank=True, required=False, default="")
    next_action = serializers.CharField(max_length=1200)


class PerformanceReviewView(MobileRoleAPIView):
    def put(self, request):
        payload = _ReviewForm(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        start, _ = period_bounds(values.pop("day"), "week")
        PerformanceReview.objects.update_or_create(owner=request.user, starts_on=start, defaults=values)
        return Response(values)


class _CompletionForm(serializers.Serializer):
    result = serializers.CharField(max_length=120)


class _RescheduleForm(serializers.Serializer):
    day = bounded_date()
    reason = serializers.CharField(max_length=255)


class _CalendarTaskForm(serializers.Serializer):
    day = bounded_date()
    time = serializers.TimeField(input_formats=["%H:%M"])
    title = serializers.CharField(max_length=240)
    description = serializers.CharField(max_length=4000, allow_blank=True, default="")
    owner_id = serializers.IntegerField(min_value=1, required=False)
    request_key = serializers.UUIDField()


class PerformanceCalendarTaskView(MobileRoleAPIView):
    def post(self, request):
        payload = _CalendarTaskForm(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        owner_id = data.get("owner_id", request.user.pk)
        if owner_id != request.user.pk:
            if self.role_code != RoleCode.ADMIN:
                raise PermissionDenied()
            get_object_or_404(_staff(request.user), pk=owner_id)
        key = f"performance-calendar:{request.user.pk}:{data['request_key']}"
        task = CrmTask.objects.filter(idempotency_key=key).select_related("owner").first()
        created = False
        if task is None:
            due = datetime.combine(data["day"], data["time"], tzinfo=TEHRAN)
            if due <= timezone.now():
                raise ValidationError({"time": "برای کارت، روز و ساعتی در آینده انتخاب کنید."})
            task, created = CrmTask.objects.get_or_create(
                idempotency_key=key,
                defaults={
                    "owner_id": owner_id, "created_by": request.user, "trigger": CALENDAR_TASK,
                    "title": data["title"], "description": data["description"], "due_at": due,
                },
            )
        if self.role_code != RoleCode.ADMIN and (task.owner_id != request.user.pk or task.customer_id):
            raise NotFound()
        return Response(
            _work_row(task, "task", "due_at", "owner"),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class PerformanceWorkActionView(MobileRoleAPIView):
    @transaction.atomic
    def post(self, request, kind, pk, action):
        if kind not in WORK:
            raise NotFound()
        item = get_object_or_404(open_items(request.user, self.role_code, kind).select_for_update(of=("self",)), pk=pk)
        _, due_field, owner_field, _ = WORK[kind]
        if action == "reschedule":
            payload = _RescheduleForm(data=request.data)
            payload.is_valid(raise_exception=True)
            day = payload.validated_data["day"]
            if day < timezone.localdate(timezone=TEHRAN):
                raise ValidationError("روز مقصد نباید در گذشته باشد.")
            previous = getattr(item, due_field)
            due = datetime.combine(day, previous.astimezone(TEHRAN).time(), tzinfo=TEHRAN)
            if day == timezone.localdate(timezone=TEHRAN) and due < timezone.now():
                raise ValidationError("موعد این ساعت گذشته است. یک روز بعد را انتخاب کنید.")
            if previous != due:
                setattr(item, due_field, due)
                item.save(update_fields=[due_field, "updated_at"])
                PerformanceReschedule.objects.create(
                    kind=kind, item_id=item.pk, actor=request.user, previous_due_at=previous,
                    due_at=due, reason=payload.validated_data["reason"],
                )
                if kind == "follow_up" and item.source_activity_id:
                    CustomerActivity.objects.filter(pk=item.source_activity_id).update(follow_up_at=due)
        else:
            payload = _CompletionForm(data=request.data)
            payload.is_valid(raise_exception=True)
            now = timezone.now()
            item.result = payload.validated_data["result"]
            item._performance_actor_id = request.user.pk
            if kind == "legacy":
                item.follow_up_done = True
                item.follow_up_done_at = now
                item.save(update_fields=["follow_up_done", "follow_up_done_at", "result", "updated_at"])
                PerformanceCredit.objects.get_or_create(
                    kind=kind, item_id=item.pk, defaults={"owner_id": item.created_by_id, "occurred_at": now, "actor_id": request.user.pk},
                )
            else:
                item.status = item.STATUS_COMPLETED
                item.completed_at = now
                item.save(update_fields=["status", "completed_at", "result", "updated_at"])
                if kind == "follow_up" and item.source_activity_id:
                    CustomerActivity.objects.filter(pk=item.source_activity_id).update(follow_up_done=True, follow_up_done_at=now)
        return Response(_work_row(item, kind, due_field, owner_field))
