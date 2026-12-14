from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import RoleCode, UserRole
from .models import CrmFollowUp, CrmTask, Customer


class MarketerScopeTests(APITestCase):
    def setUp(self):
        users = get_user_model().objects
        self.admin = users.create_superuser("crm-root")
        self.operator = users.create_user("marketer", is_staff=True)
        self.other = users.create_user("other-marketer")
        for user in (self.operator, self.other):
            UserRole.objects.create(user=user, role=RoleCode.MARKETER, is_active=True)
        self.base = "/api/v1/crm/mobile/"
        self.client.force_authenticate(self.operator)

    def test_create_scope_duplicate_and_manual_assignment(self):
        other = Customer.objects.create(name="Other", phone="09121111111", assigned_to=self.other, created_by=self.operator)
        own = self.client.post(self.base + "customers/", {"phone": "09122222222", "name": "Own", "assigned_to": self.other.pk}, format="json")
        self.assertEqual(own.status_code, 201, own.data)
        self.assertEqual(Customer.objects.get(pk=own.data["id"]).assigned_to, self.operator)
        self.assertEqual(self.client.post(self.base + "customers/", {"phone": "+989121111111", "name": "Other"}, format="json").status_code, 400)
        url = self.base + f"customers/{other.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Attempt"}, format="json").status_code, 404)
        task = CrmTask.objects.create(owner=self.operator, customer=other, title="Forbidden", status=CrmTask.STATUS_OPEN)
        self.assertEqual(self.client.get(self.base + "work/").data["tasks"], [])
        self.assertEqual(self.client.post(self.base + f"tasks/{task.pk}/complete/", {}).status_code, 404)
        assign = f"/api/crm/customers/{other.pk}/assign/"
        self.assertEqual(self.client.post(assign, {"assignee_id": self.operator.pk}, format="json").status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(assign, {"assignee_id": self.operator.pk}, format="json").status_code, 200)
        self.client.force_authenticate(self.operator)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(len(self.client.get(self.base + "work/").data["tasks"]), 1)

    def test_staff_flag_does_not_grant_site_admin_permissions(self):
        self.assertEqual(self.client.get("/api/crm/customers/").status_code, 403)
        self.assertEqual(self.client.patch("/api/site-settings/", {"site_name": "Denied"}, format="json").status_code, 403)

    def test_mobile_activity_and_follow_up_are_scoped_and_idempotent(self):
        own = Customer.objects.create(name="Own", phone="09122222222", assigned_to=self.operator)
        other = Customer.objects.create(name="Other", phone="09121111111", assigned_to=self.other)
        url = self.base + "customers/{}/activities/"
        payload = {
            "event_uuid": str(uuid4()),
            "customer_id": own.pk,
            "channel": "whatsapp",
            "body": "درخواست پیش‌فاکتور",
            "follow_up_at": (timezone.now() + timedelta(days=1)).isoformat(),
        }

        rejected = self.client.post(url.format(other.pk), payload, format="json")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        blocked = self.client.post(url.format(other.pk), {**payload, "customer_id": other.pk}, format="json")
        self.assertEqual(blocked.status_code, 404, blocked.data)
        created = self.client.post(url.format(own.pk), payload, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        follow_up = CrmFollowUp.objects.get(pk=created.data["follow_up_id"])
        self.assertEqual(follow_up.owner, self.operator)
        self.assertEqual(follow_up.customer, own)
        replay = self.client.post(url.format(own.pk), payload, format="json")
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(replay.data["follow_up_id"], follow_up.pk)
