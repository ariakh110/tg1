from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import RoleCode, UserRole
from messaging.models import MessagingSettings, OutboundMessage
from messaging.providers.kavenegar import SendResult as SmsResult
from messaging.providers.telegram import SendResult

from .contact_cards import dispatch_contact_cards
from .models import CrmContactCardRequest, CrmContactChannel, Customer


class ContactCardTests(APITestCase):
    def setUp(self):
        users = get_user_model().objects
        self.admin = users.create_user(username="cards-admin", is_superuser=True)
        self.sales = users.create_user(username="cards-sales")
        UserRole.objects.create(user=self.sales, role=RoleCode.CRM_SALES, is_active=True)
        self.customer = Customer.objects.create(name="مشتری", phone="09120000111", assigned_to=self.sales)
        self.web = f"/api/crm/customers/{self.customer.pk}/contact-cards/"
        self.mobile = f"/api/v1/crm/mobile/customers/{self.customer.pk}/contact-cards/"
        self.payload = {
            "request_key": str(uuid4()), "sms_phone": "۰۹۱۲۰۰۰۰۱۱۱",
            "messenger": "whatsapp", "messenger_phone": "+۹۸۹۱۲0000222",
            "confirmed": True,
        }
        self.client.force_authenticate(self.admin)

    @patch("customers.contact_cards.send_sms")
    def test_mobile_and_web_see_separate_destinations_and_explicit_whatsapp_status(self, sms):
        sms.return_value = SimpleNamespace(status=OutboundMessage.STATUS_SENT, provider_message_id="1")
        response = self.client.post(self.web, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        card = response.data
        self.assertEqual(
            {row["channel"]: (row["phone"], row["status"]) for row in card["deliveries"]},
            {"sms": ("09120000111", "queued"), "whatsapp": ("09120000222", "draft")},
        )
        self.assertEqual(self.client.post(self.web, self.payload, format="json").data["id"], card["id"])
        self.assertFalse(sms.called)
        self.assertEqual(dispatch_contact_cards(), 1)
        self.assertEqual(dispatch_contact_cards(), 0)
        sms.assert_called_once()
        self.assertEqual(sms.call_args.args[0], "09120000111")
        self.assertIn("https://kavehmetal.com/contact", sms.call_args.args[1])
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.extra_phones, [])
        self.assertFalse(CrmContactChannel.objects.exists())
        self.client.force_authenticate(self.sales)
        response = self.client.patch(self.mobile, {"id": card["id"]}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            {row["status"] for row in response.data["deliveries"]},
            {"accepted", "manual_sent"},
        )
        detail = self.client.get(f"/api/v1/crm/mobile/customers/{self.customer.pk}/")
        self.assertEqual(detail.data["contact_cards"][0]["id"], card["id"])

    def test_explicit_alternate_save_and_assigned_customer_scope(self):
        other = Customer.objects.create(name="مشتری دیگر", phone="09120000333")
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(f"/api/v1/crm/mobile/customers/{other.pk}/contact-cards/").status_code, 404)
        self.assertEqual(self.client.get(self.web).status_code, 403)
        response = self.client.post(self.mobile, {**self.payload, "save_numbers": True}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.phone, "09120000111")
        self.assertEqual(self.customer.extra_phones[0]["phone"], "09120000222")

    def test_rejects_unconfirmed_conflicting_and_revoked_destinations(self):
        self.assertEqual(self.client.post(self.web, {**self.payload, "confirmed": False}, format="json").status_code, 400)
        other = Customer.objects.create(name="مشتری دیگر", phone="09120000333", extra_phones=[{"phone": "09120000222"}])
        response = self.client.post(self.web, self.payload, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertNotIn(other.name, str(response.data))
        other.delete()
        CrmContactChannel.objects.create(customer=self.customer, channel="sms", consent="revoked")
        self.assertEqual(self.client.post(self.web, self.payload, format="json").status_code, 400)
        self.assertEqual(CrmContactCardRequest.objects.count(), 0)

    @patch("customers.contact_cards.send_sms")
    def test_recheck_revocation_before_delivery(self, sms):
        response = self.client.post(self.web, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        CrmContactChannel.objects.create(customer=self.customer, channel="sms", consent="revoked")
        dispatch_contact_cards()
        self.assertFalse(sms.called)
        rows = self.client.get(self.web).data[0]["deliveries"]
        self.assertEqual(next(row["status"] for row in rows if row["channel"] == "sms"), "blocked")

    def test_mobile_offline_replay_does_not_duplicate_a_card(self):
        self.client.force_authenticate(self.sales)
        policy = self.client.get("/api/v1/crm/mobile-call-policy/").data
        now = timezone.now().isoformat()
        payload = {
            "event_uuid": str(uuid4()), "policy_revision": policy["revision"],
            "role_code": "CRM_SALES", "phone": self.customer.phone,
            "customer_id": self.customer.pk, "direction": "outbound", "summary": "تماس فروش",
            "outcome": "answered", "call_at": now, "consented_at": now,
            "contact_card": {key: value for key, value in self.payload.items() if key != "request_key"},
        }
        url = "/api/v1/crm/mobile-call-captures/"
        first = self.client.post(url, payload, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        duplicate = self.client.post(url, payload, format="json")
        self.assertEqual(duplicate.status_code, 200, duplicate.data)
        self.assertEqual(first.data["contact_card"]["id"], duplicate.data["contact_card"]["id"])
        self.assertEqual(CrmContactCardRequest.objects.count(), 1)

    def test_web_intake_creates_one_card_and_returns_it_on_replay(self):
        payload = {
            "request_key": str(uuid4()), "phone": self.customer.phone, "summary": "تماس فروش",
            "next_action": "پیگیری", "contact_card": {key: value for key, value in self.payload.items() if key != "request_key"},
        }
        url = "/api/crm/phone-intake/"
        first = self.client.post(url, payload, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        duplicate = self.client.post(url, payload, format="json")
        self.assertEqual(duplicate.status_code, 200, duplicate.data)
        self.assertEqual(first.data["contact_card"]["id"], duplicate.data["contact_card"]["id"])
        self.assertEqual(CrmContactCardRequest.objects.count(), 1)

    @override_settings(
        CRM_CARD_TELEGRAM_BOT="ContactCardTestBot", CRM_CARD_TELEGRAM_TOKEN="test-token",
        CRM_CARD_TELEGRAM_WEBHOOK_SECRET="test-secret",
    )
    @patch("customers.contact_cards.telegram.send_message")
    @patch("customers.contact_cards.send_sms")
    def test_telegram_invite_is_private_authenticated_and_single_use(self, sms, send):
        sms.return_value = SimpleNamespace(status=OutboundMessage.STATUS_SENT, provider_message_id="1")
        send.return_value = SendResult(ok=True, message_id="2")
        response = self.client.post(self.web, {**self.payload, "messenger": "telegram"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(dispatch_contact_cards(), 1)
        token = sms.call_args.args[1].split("?start=")[1]
        sms.assert_called_once()
        url = "/api/crm/contact-cards/telegram/"
        message = {"message": {"chat": {"type": "private", "id": 123}, "from": {"id": 123}, "text": f"/start {token}"}}
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(url, message, format="json").status_code, 403)
        header = {"HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN": "test-secret"}
        self.assertEqual(self.client.post(url, message, format="json", **header).status_code, 200)
        self.assertEqual(self.client.post(url, message, format="json", **header).status_code, 200)
        self.assertEqual(dispatch_contact_cards(), 1)
        self.assertEqual(dispatch_contact_cards(), 0)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], "123")


    def test_text_setting_is_used_for_future_cards_only(self):
        first = self.client.post(self.web, self.payload, format="json").data
        self.assertIn("https://kavehmetal.com/contact", first["text"])
        text = "راه ارتباطی کاوه‌متال\nhttps://kavehmetal.com/contact"
        config = self.client.patch("/api/messaging/settings/", {"crm_contact_card_text": text}, format="json")
        self.assertEqual(config.status_code, 200, config.data)
        self.assertEqual(config.data["crm_contact_card_text"], text)
        self.assertIn("09132751779", config.data["crm_contact_card_default_text"])
        later = self.client.post(
            self.web, {**self.payload, "request_key": str(uuid4())}, format="json",
        )
        self.assertEqual(later.data["text"], text)
        history = self.client.get(self.web).data
        self.assertEqual(next(row for row in history if row["id"] == first["id"])["text"], first["text"])

    @patch("customers.contact_cards.kavenegar.get_status")
    @patch("messaging.service.kavenegar.send_sms")
    def test_sms_receipts_distinguish_acceptance_carrier_and_delivery(self, send, lookup):
        cfg = MessagingSettings.load()
        cfg.sms_enabled = True
        cfg.kavenegar_api_key = "test-key"
        cfg.save()
        send.return_value = SmsResult(ok=True, status="sent", message_id="999")
        card = self.client.post(self.web, self.payload, format="json").data
        dispatch_contact_cards()
        sms = OutboundMessage.objects.get(provider_message_id="999")
        def sms_delivery(item):
            return next(row for row in item["deliveries"] if row["channel"] == "sms")
        initial = sms_delivery(self.client.get(self.web).data[0])
        self.assertEqual(initial["status"], "accepted")
        self.assertEqual(initial["provider_reference"], "999")
        self.assertNotIn("receipt_status", initial)
        request = {"id": card["id"], "action": "check_sms"}
        self.assertEqual(self.client.patch(self.web, request, format="json").status_code, 400)
        lookup.assert_not_called()
        OutboundMessage.objects.filter(pk=sms.pk).update(updated_at=timezone.now() - timedelta(seconds=31))
        lookup.return_value = SmsResult(ok=True, raw={"entry": {"messageid": 999, "status": 4}})
        receipt = self.client.patch(self.web, request, format="json")
        self.assertEqual(receipt.status_code, 200, receipt.data)
        self.assertEqual(sms_delivery(receipt.data)["receipt_status"], "sent_to_carrier")
        url = f"/api/messaging/kavenegar/status/{cfg.webhook_secret}/"
        self.client.get(f"{url}?messageid=999&status=10")
        self.client.get(f"{url}?messageid=999&status=4")
        final = sms_delivery(self.client.get(self.web).data[0])
        self.assertEqual(final["receipt_status"], "delivered")
        lookup.assert_called_once_with("test-key", "999")
        send.assert_called_once()

    @patch("messaging.service.kavenegar.send_sms", return_value=SmsResult(
        ok=True, status="sent", message_id="777", raw={"entry": {"messageid": 777, "status": 11}},
    ))
    def test_initial_sms_failure_receipt_is_visible_to_assigned_sales_user(self, send):
        cfg = MessagingSettings.load()
        cfg.sms_enabled = True
        cfg.kavenegar_api_key = "test-key"
        cfg.save()
        self.client.post(self.web, self.payload, format="json")
        dispatch_contact_cards()
        self.client.force_authenticate(self.sales)
        deliveries = self.client.get(self.mobile).data[0]["deliveries"]
        self.assertEqual(next(row for row in deliveries if row["channel"] == "sms")["receipt_status"], "undelivered")
        send.assert_called_once()

    @patch("customers.contact_cards.send_sms")
    def test_followup_can_select_multiple_messengers_with_no_sms(self, sms):
        CrmContactChannel.objects.create(customer=self.customer, channel="sms", consent="revoked")
        text = "متن اختصاصی پیگیری"
        response = self.client.post(self.web, {
            "request_key": str(uuid4()), "confirmed": True, "text": text,
            "destinations": [
                {"channel": "whatsapp", "phone": "09120000222"},
                {"channel": "telegram", "phone": "09120000111"},
                {"channel": "bale", "chat_url": "https://ble.ir/example_bale"},
                {"channel": "rubika", "chat_url": "https://rubika.ir/example_rubika"},
            ],
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["text"], text)
        self.assertEqual({row["channel"]: row["status"] for row in response.data["deliveries"]}, {
            "whatsapp": "draft", "telegram": "draft", "bale": "draft", "rubika": "draft",
        })
        self.assertEqual(dispatch_contact_cards(), 0)
        sms.assert_not_called()
        result = self.client.patch(self.web, {
            "id": response.data["id"], "action": "mark_sent", "channel": "rubika",
        }, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(next(row for row in result.data["deliveries"] if row["channel"] == "rubika")["status"], "manual_sent")

    @patch("customers.contact_cards.send_bale")
    def test_automatic_bale_requires_consent_and_rechecks_when_dispatched(self, send):
        payload = {
            "request_key": str(uuid4()), "confirmed": True,
            "destinations": [{"channel": "bale", "phone": self.customer.phone}],
        }
        self.assertEqual(self.client.post(self.web, payload, format="json").status_code, 400)
        consent = CrmContactChannel.objects.create(customer=self.customer, channel="bale", consent="granted")
        accepted = self.client.post(self.web, payload, format="json")
        self.assertEqual(accepted.status_code, 201, accepted.data)
        consent.consent = "revoked"
        consent.save(update_fields=["consent"])
        dispatch_contact_cards()
        self.assertEqual(self.client.get(self.web).data[0]["deliveries"][0]["status"], "blocked")
        send.assert_not_called()

    def test_messenger_url_and_duplicate_channels_are_rejected(self):
        for destinations in (
            [{"channel": "rubika", "chat_url": "https://rubika.ir.evil.invalid/customer"}],
            [{"channel": "bale", "chat_url": "https://ble.ir@evil.invalid/customer"}],
            [{"channel": "sms", "phone": self.customer.phone}] * 2,
        ):
            response = self.client.post(self.web, {
                "request_key": str(uuid4()), "confirmed": True, "destinations": destinations,
            }, format="json")
            self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(CrmContactCardRequest.objects.exists())
