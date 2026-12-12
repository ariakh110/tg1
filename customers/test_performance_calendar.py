from datetime import date, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from accounts.models import RoleCode, UserRole
from .models import (
    CrmFollowUp, CrmOpportunity, CrmTask, Customer, PerformanceCredit, PerformanceGoal, PerformanceReschedule,
)
from .performance_calendar import TEHRAN, _goal_pace, period_bounds

API = "/api/crm/performance-calendar/"


class PerformanceCalendarTests(APITestCase):
    def setUp(self):
        users = get_user_model().objects
        self.manager = users.create_user(username="planner-manager", is_staff=True)
        self.sales = users.create_user(username="planner-sales")
        self.other = users.create_user(username="planner-other")
        self.buyer = users.create_user(username="planner-buyer")
        for user in (self.sales, self.other):
            UserRole.objects.create(user=user, role=RoleCode.CRM_SALES, is_active=True)
        self.now = datetime(2026, 12, 12, 10, 0, tzinfo=TEHRAN)
        clock = patch("customers.performance_calendar.timezone.now", return_value=self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.customer = Customer.objects.create(name="Planner customer", phone="09120000161", assigned_to=self.sales)
        self.task = CrmTask.objects.create(title="My task", owner=self.sales, customer=self.customer, due_at=self.now)
        self.other_task = CrmTask.objects.create(title="Other task", owner=self.other, due_at=self.now)
        self.client.force_authenticate(self.sales)

    def test_jalali_periods(self):
        self.assertEqual(period_bounds(date(2026, 12, 14), "week"), (date(2026, 12, 12), date(2026, 12, 19)))
        self.assertEqual(period_bounds(date(2026, 12, 12), "season"), (date(2026, 9, 23), date(2026, 12, 22)))
        self.assertEqual(period_bounds(date(2027, 1, 1), "season")[1], date(2027, 3, 21))

    def test_goal_pace_uses_elapsed_and_remaining_working_days(self):
        start, end = period_bounds(self.now.date(), "week")
        self.assertEqual(_goal_pace(12, 0, start, end, start), {
            "status": "on_track", "gap": 0, "days_left": 6, "daily_target": 2,
        })
        self.assertEqual(_goal_pace(12, 3, start, end, date(2026, 12, 16)), {
            "status": "behind", "gap": 5, "days_left": 2, "daily_target": 5,
        })
        self.assertEqual(_goal_pace(12, 3, start, end, date(2026, 12, 18)), {
            "status": "behind", "gap": 9, "days_left": 0, "daily_target": None,
        })
        self.assertEqual(_goal_pace(12, 0, start, end, start - timedelta(days=1))["status"], "upcoming")
        self.assertEqual(_goal_pace(12, 3, start, end, end)["status"], "closed")
        self.assertEqual(_goal_pace(12, 12, start, end, end)["status"], "reached")

    def test_suggested_work_prefers_oldest_accessible_open_item_today(self):
        late = CrmFollowUp.objects.create(
            customer=self.customer, owner=self.sales, title="Late follow-up", due_at=self.now - timedelta(days=1),
        )
        CrmTask.objects.filter(pk=self.other_task.pk).update(due_at=self.now - timedelta(days=2))
        suggestion = self.client.get(API).data["suggested_work"]
        self.assertEqual((suggestion["kind"], suggestion["id"]), ("follow_up", late.pk))
        self.assertIsNone(self.client.get(API + "?day=2026-12-13").data["suggested_work"])
        self.assertIsNone(self.client.get(API + "?view=week").data["suggested_work"])

    def test_calendar_kpis_use_selected_dates_and_scoped_opportunities(self):
        private_customer = Customer.objects.create(name="Private", phone="09120000162", assigned_to=self.other)
        won, lost, open_stage = CrmOpportunity.STAGE_WON, CrmOpportunity.STAGE_LOST, CrmOpportunity.STAGE_NEW_INQUIRY
        rows = [
            (self.sales, self.customer, won, self.now, True),
            (self.sales, self.customer, lost, self.now - timedelta(hours=1), True),
            (self.sales, self.customer, open_stage, self.now - timedelta(days=1, hours=2), True),
            (self.sales, self.customer, won, self.now - timedelta(days=1) + timedelta(hours=1), True),
            (self.sales, self.customer, won, self.now + timedelta(hours=1), True),
            (self.other, self.customer, won, self.now, True),
            (self.sales, private_customer, won, self.now, True),
            (self.sales, self.customer, won, self.now, False),
        ]
        for owner, customer, stage, timestamp, active in rows:
            opportunity = CrmOpportunity.objects.create(
                title="KPI fixture", owner=owner, customer=customer, stage=stage, is_active=active,
                closed_at=timestamp if stage in CrmOpportunity.CLOSED_STAGES else None,
            )
            CrmOpportunity.objects.filter(pk=opportunity.pk).update(created_at=timestamp)
        PerformanceCredit.objects.create(kind="task", item_id=self.task.pk, owner=self.sales, occurred_at=self.now)
        PerformanceCredit.objects.create(kind="task", item_id=self.other_task.pk, owner=self.other, occurred_at=self.now)

        kpis = self.client.get(API).data["kpis"]
        self.assertEqual(kpis["current"], {
            "completed": 1, "new_opportunities": 2, "won": 1, "closed": 2, "win_rate": 0.5,
        })
        self.assertEqual(kpis["previous"], {
            "completed": 0, "new_opportunities": 1, "won": 0, "closed": 0, "win_rate": None,
        })
        self.assertEqual(kpis["comparison"], "elapsed")
        previous_day = self.client.get(API + "?day=2026-12-11").data["kpis"]
        self.assertEqual(previous_day["comparison"], "full")
        self.assertEqual(previous_day["current"]["won"], 1)
        self.assertIsNone(self.client.get(API + "?day=2026-12-13").data["kpis"]["previous"])

        self.client.force_authenticate(self.manager)
        manager = self.client.get(API).data["kpis"]["current"]
        self.assertEqual((manager["completed"], manager["new_opportunities"], manager["won"]), (2, 4, 3))

    def test_calendar_kpis_distinguish_zero_win_rate_from_no_closed_opportunities(self):
        opportunity = CrmOpportunity.objects.create(
            title="Lost opportunity", owner=self.sales, customer=self.customer,
            stage=CrmOpportunity.STAGE_LOST, closed_at=self.now,
        )
        self.assertEqual(self.client.get(API + "?view=week").data["kpis"]["current"]["win_rate"], 0)
        opportunity.is_active = False
        opportunity.save(update_fields=["is_active"])
        self.assertIsNone(self.client.get(API + "?view=season").data["kpis"]["current"]["win_rate"])

    def test_week_accepts_independent_metric_goals_and_preserves_legacy_goal(self):
        self.client.force_authenticate(self.manager)
        url = API + "goals/"
        base = {"day": "2026-12-12", "period": "week", "owner_id": self.sales.pk, "title": "Weekly work", "target": 3}
        legacy = self.client.put(url, base)
        self.assertEqual(legacy.status_code, 200, legacy.data)
        self.assertEqual(legacy.data["metric"], "completed")
        for metric in ("new_opportunities", "won"):
            created = self.client.post(url, {**base, "metric": metric, "title": metric})
            self.assertEqual(created.status_code, 201, created.data)
            self.assertEqual(self.client.post(url, {**base, "metric": metric}).status_code, 409)
        changed = self.client.put(url, {**base, "metric": "won", "target": 5})
        self.assertEqual(changed.data["target"], 5)
        self.assertEqual(PerformanceGoal.objects.get(pk=legacy.data["id"]).target, 3)
        self.assertEqual(self.client.post(url, {**base, "owner_id": None}, format="json").status_code, 201)
        self.assertEqual(self.client.post(url, {**base, "owner_id": None}, format="json").status_code, 409)

        private_customer = Customer.objects.create(name="Private", phone="09120000163", assigned_to=self.other)
        for owner, customer in ((self.sales, self.customer), (self.sales, private_customer), (self.other, self.customer)):
            CrmOpportunity.objects.create(
                title="Won", owner=owner, customer=customer, stage=CrmOpportunity.STAGE_WON, closed_at=self.now,
            )
        self.client.force_authenticate(self.sales)
        result = self.client.get(API + "?view=week").data["goals"]
        self.assertEqual({row["metric"]: row["actual"] for row in result}, {"completed": 0, "new_opportunities": 1, "won": 1})
        self.assertEqual(self.client.post(url, {**base, "metric": "won"}).status_code, 403)

    def test_calendar_cards_for_tuesday_are_idempotent_and_visible_to_owner(self):
        url = API + "work/"
        base = {"day": "2026-12-15", "time": "09:30", "title": "Call supplier", "description": "Check delivery", "request_key": str(uuid4())}
        self.assertEqual(self.client.post(url, {**base, "owner_id": self.other.pk}).status_code, 403)
        created = self.client.post(url, base)
        self.assertEqual(created.status_code, 201, created.data)
        replay = self.client.post(url, base)
        self.assertEqual((replay.status_code, replay.data["id"]), (200, created.data["id"]))
        self.assertEqual(created.data["time_label"], "۰۹:۳۰")
        self.assertEqual(created.data["description"], "Check delivery")
        self.assertEqual(self.client.post(url, {**base, "day": "2026-12-12", "request_key": str(uuid4())}).status_code, 400)
        self.assertEqual(self.client.post(url, {**base, "title": "Call warehouse", "request_key": str(uuid4())}).status_code, 201)
        week = self.client.get(API + "?view=week").data["week"]
        self.assertEqual(next(row["open"] for row in week if row["day"] == date(2026, 12, 15)), 2)

        self.client.force_authenticate(self.manager)
        delegated = self.client.post(url, {**base, "owner_id": self.other.pk})
        self.assertEqual(delegated.status_code, 201, delegated.data)
        self.assertNotEqual(delegated.data["id"], created.data["id"])
        self.client.force_authenticate(self.other)
        items = self.client.get(API + "?day=2026-12-15").data["items"]
        self.assertEqual([item["id"] for item in items], [delegated.data["id"]])

    def test_scope_and_private_weekly_review(self):
        response = self.client.get(API)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data["items"]], [self.task.pk])
        self.assertEqual(response.data["suggested_work"]["id"], self.task.pk)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.client.post(API + f"work/task/{self.other_task.pk}/complete/", {"result": "result"}).status_code, 404)
        self.assertEqual(self.client.post(API + "work/invalid/1/complete/", {"result": "result"}).status_code, 404)
        self.assertEqual(self.client.put(API + "goals/", {}).status_code, 403)
        self.assertEqual(self.client.put(API + "review/", {"day": "2026-12-12", "next_action": "My plan"}).status_code, 200)
        self.client.force_authenticate(self.manager)
        response = self.client.get(API + "?view=week")
        self.assertIsNone(response.data["review"])
        self.assertEqual({row["id"] for row in response.data["items"]}, {self.task.pk, self.other_task.pk})
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get(API).status_code, 403)

    def test_reschedule_and_reward_with_one_credit_and_original_owner(self):
        self.client.force_authenticate(self.manager)
        goal = self.client.put(API + "goals/", {
            "day": "2026-12-12", "period": "week", "owner_id": self.sales.pk,
            "title": "Weekly target", "target": 1, "reward": "Badge",
        })
        self.assertEqual(goal.status_code, 200, goal.data)
        approve = API + f"goals/{goal.data['id']}/approve/"
        self.assertEqual(self.client.post(approve).status_code, 400)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(API).data["goals"][0]["pace"]["daily_target"], 1)
        url = API + f"work/task/{self.task.pk}/"
        self.assertEqual(self.client.post(url + "reschedule/", {"day": "2026-12-13", "reason": "Agreed with customer"}).status_code, 200)
        self.assertEqual(PerformanceReschedule.objects.get(item_id=self.task.pk).actor, self.sales)
        self.assertEqual(PerformanceCredit.objects.count(), 0)
        self.assertEqual(self.client.post(url + "complete/", {"result": "  "}).status_code, 400)
        self.assertEqual(self.client.post(url + "complete/", {"result": "Agreed"}).status_code, 200)
        self.assertEqual(self.client.post(url + "complete/", {"result": "Repeated"}).status_code, 404)
        CrmTask.objects.filter(pk=self.task.pk).update(owner=self.other)
        credit = PerformanceCredit.objects.get(kind="task", item_id=self.task.pk)
        self.assertEqual(credit.owner, self.sales)
        self.assertEqual(credit.actor, self.sales)
        self.assertEqual(self.client.get(API + "?view=week").data["completed"], 1)
        self.client.force_authenticate(self.manager)
        self.assertEqual(self.client.post(approve).data["reward_status"], "approved")
        approved = PerformanceGoal.objects.get(pk=goal.data["id"]).approved_at
        self.assertEqual(self.client.post(approve).data["reward_status"], "approved")
        self.assertEqual(PerformanceGoal.objects.get(pk=goal.data["id"]).approved_at, approved)

    def test_existing_crm_completion_records_credit(self):
        follow_up = CrmFollowUp.objects.create(customer=self.customer, owner=self.sales, title="Call back", due_at=self.now + timedelta(days=1))
        self.client.force_authenticate(self.manager)
        response = self.client.post(f"/api/crm/follow-ups/{follow_up.pk}/complete/", {"result": "Confirmed"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(PerformanceCredit.objects.get(kind="follow_up", item_id=follow_up.pk).owner, self.sales)
