from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import CrmContactChannel, Customer


class ContactPhonesTests(APITestCase):
    def setUp(self):
        users = get_user_model().objects
        self.admin = users.create_superuser("phone-admin")
        self.customer = Customer.objects.create(
            name="شرکت نمونه", phone="09121111111", extra_phones=["02122334455"],
        )
        self.url = f"/api/crm/customers/{self.customer.pk}/phones/"

    def test_edit_primary_add_named_lines_and_reset_only_granted_consent(self):
        sms = CrmContactChannel.objects.create(customer=self.customer, channel="sms", consent="granted")
        bale = CrmContactChannel.objects.create(customer=self.customer, channel="bale", consent="revoked")
        self.client.force_authenticate(self.admin)
        response = self.client.patch(self.url, {
            "phone": "+۹۸۹۱۲۲۲۲۲۲۲۲",
            "extra_phones": [
                {"phone": "۰۲۱۲۲۳۳۴۴۵۵", "contact_name": "خانم احمدی"},
                {"phone": "۰۹۱۲۳۳۳۳۳۳۳", "contact_name": "آقای رضایی"},
            ],
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.phone, "09122222222")
        self.assertEqual(self.customer.extra_phones, [
            {"phone": "02122334455", "label": "خانم احمدی", "contact_name": "خانم احمدی"},
            {"phone": "09123333333", "label": "آقای رضایی", "contact_name": "آقای رضایی"},
        ])
        self.assertEqual(response.data["extra_phones"], self.customer.extra_phones)
        sms.refresh_from_db()
        bale.refresh_from_db()
        self.assertEqual((sms.consent, bale.consent), ("unknown", "revoked"))

    def test_reject_duplicate_and_unprivileged_updates(self):
        Customer.objects.create(name="دیگری", phone="09128888888", extra_phones=[{"number": "+989127777777"}])
        payload = {"phone": self.customer.phone, "extra_phones": [{"phone": "09127777777", "contact_name": "نمونه"}]}
        self.client.force_authenticate(get_user_model().objects.create_user("phone-outsider"))
        self.assertEqual(self.client.patch(self.url, payload, format="json").status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.patch(self.url, payload, format="json").status_code, 400)
        payload["extra_phones"][0]["phone"] = self.customer.phone
        self.assertEqual(self.client.patch(self.url, payload, format="json").status_code, 400)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.extra_phones, ["02122334455"])
