from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from accounts.models import RoleCode, UserRole
from customers.models import CrmContactChannel, Customer

from .models import MessagingContactGroup, MessagingContactGroupMember, MessagingSettings
from .providers.safir import SendResult


class GroupBaleConsentTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(username="admin-bale", is_superuser=True)
        self.client.force_authenticate(self.admin)
        self.group = MessagingContactGroup.objects.create(name="Bale group", source="kavenegar")
        self.url = f"/api/messaging/groups/{self.group.pk}/bale-consent/"
        self.audience = {"channel": "bale", "group_ids": [self.group.pk]}

    def member(self, phone, *, customer=None):
        MessagingContactGroupMember.objects.create(group=self.group, phone=phone, customer=customer, name="مخاطب")

    def consent(self, customer, state="granted", channel="bale"):
        return CrmContactChannel.objects.create(customer=customer, channel=channel, consent=state)

    def test_import_only_records_explicit_members_and_keeps_revocation(self):
        active = Customer.objects.create(name="موجود", phone="+989120000001")
        revoked = Customer.objects.create(name="انصراف", phone="09120000002")
        self.consent(revoked, "revoked")
        self.consent(active, channel="sms")
        for phone in ("09120000001", "09120000002", "09120000003", "09120000004"):
            self.member(phone)
        payload = {
            "phones": "۰۹۱۲۰۰۰۰۰۰۱\n09120000002\n09120000003\n09120000005",
            "evidence": "فرم رضایت بله ۱۲ آذر",
        }
        preview = self.client.post(self.url, payload, format="json")
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data["eligible_count"], 2)
        self.assertEqual(preview.data["new_customer_count"], 1)
        self.assertEqual(preview.data["revoked_count"], 1)
        self.assertEqual(preview.data["outside_group_count"], 1)
        self.assertFalse(Customer.objects.filter(phone="09120000003").exists())

        confirmed = {**payload, "confirmed": True, "preview_hash": preview.data["preview_hash"]}
        response = self.client.post(self.url, confirmed, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["recorded_count"], 2)
        self.assertEqual(revoked.contact_channels.get(channel="bale").consent, "revoked")
        self.assertEqual(active.contact_channels.get(channel="bale").updated_by, self.admin)
        self.assertFalse(Customer.objects.filter(phone__in=["09120000004", "09120000005"]).exists())
        self.assertEqual(self.client.post(self.url, confirmed, format="json").status_code, 409)

        audience = self.client.post("/api/messaging/audience-preview/", self.audience, format="json")
        self.assertEqual(audience.data["valid_count"], 2)

    def test_changed_consent_blocks_an_old_confirmation(self):
        customer = Customer.objects.create(name="مخاطب", phone="09120000001")
        self.member(customer.phone, customer=customer)
        data = {"phones": customer.phone, "evidence": "فرم رضایت"}
        preview = self.client.post(self.url, data, format="json")
        self.consent(customer, "revoked")
        response = self.client.post(self.url, {**data, "confirmed": True, "preview_hash": preview.data["preview_hash"]}, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(customer.contact_channels.get(channel="bale").consent, "revoked")

    def test_scoped_marketer_cannot_record_group_consent(self):
        marketer = get_user_model().objects.create_user(username="scoped-marketer")
        UserRole.objects.create(user=marketer, role=RoleCode.MARKETER, is_active=True)
        self.client.force_authenticate(marketer)
        response = self.client.post(self.url, {"phones": "09120000001", "evidence": "فرم رضایت"}, format="json")
        self.assertEqual(response.status_code, 403)

    @patch("messaging.views.service.send_bulk_recipients", return_value={"sent": 45, "failed": 0, "skipped": 0})
    def test_preview_and_send_select_a_distinct_batch(self, send):
        customers = Customer.objects.bulk_create(
            [Customer(name=f"مخاطب {i}", phone=f"0912000{i:04}") for i in range(245)]
        )
        MessagingContactGroupMember.objects.bulk_create(
            [MessagingContactGroupMember(group=self.group, phone=row.phone, customer=row) for row in customers]
        )
        CrmContactChannel.objects.bulk_create(
            [CrmContactChannel(customer=row, channel="bale", consent="granted") for row in customers]
        )
        url = "/api/messaging/audience-preview/"
        first = self.client.post(url, {**self.audience, "batch": 1}, format="json").data
        last = self.client.post(url, {**self.audience, "batch": 2}, format="json").data
        self.assertEqual((first["valid_count"], last["valid_count"], last["eligible_count"]), (200, 45, 245))
        self.assertEqual(first["campaign_hash"], last["campaign_hash"])
        body = {**self.audience, "batch": 2, "message": "آزمایش", "confirmed": True}
        send_url = "/api/messaging/send-bulk/"
        rejected = self.client.post(send_url, {**body, "expected_audience_hash": first["audience_hash"]}, format="json")
        self.assertEqual(rejected.status_code, 409)
        send.assert_not_called()
        response = self.client.post(send_url, {**body, "expected_audience_hash": last["audience_hash"]}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(send.call_args.kwargs["channel"], "bale")
        self.assertEqual(send.call_args.kwargs["tag"], "")
        self.assertEqual([row["phone"] for row in send.call_args.args[0]], [row.phone for row in customers[200:]])


    @patch("messaging.service.safir.send_message", return_value=SendResult(ok=True, message_id="mock-123"))
    def test_only_documented_recipient_reaches_safir(self, send):
        cfg = MessagingSettings.load()
        cfg.safir_enabled = True
        cfg.safir_access_key = "mock-key"
        cfg.safir_bot_id = "123"
        cfg.save()

        granted = Customer.objects.create(name="مجاز", phone="09120000001")
        revoked = Customer.objects.create(name="انصراف", phone="09120000002")
        self.consent(granted)
        self.consent(revoked, "revoked")
        self.member(granted.phone, customer=granted)
        # A stale group link must not borrow the first customer's permission.
        self.member(revoked.phone, customer=granted)
        data = {**self.audience, "batch": 1}
        preview = self.client.post("/api/messaging/audience-preview/", data, format="json").data
        self.assertEqual(preview["valid_count"], 1)
        self.assertEqual(preview["consent_excluded_by_reason"]["revoked"], 1)
        response = self.client.post("/api/messaging/send-bulk/", {
            **data, "message": "پیام نمونه", "confirmed": True, "expected_audience_hash": preview["audience_hash"],
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["sent"], 1)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[2], "989120000001")
