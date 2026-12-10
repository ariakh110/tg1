from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from assistant.purchase_inquiries import RequestedItemSerializer, available_categories

from .models import TrailerListing


class TrailerShowroomTests(APITestCase):
    def test_settings_toggle_hides_inventory_and_inquiry_then_restores_them(self):
        admin = get_user_model().objects.create_superuser(username="trailer-settings")
        self.client.force_authenticate(admin)
        self.assertTrue(self.client.get("/api/site-settings/").data["sections"]["trailers"])
        listing = TrailerListing.objects.create(reference="test", title="تریلر", kind="flatbed", condition="new", is_published=True)
        for enabled, code in ((False, 404), (True, 200)):
            response = self.client.patch("/api/site-settings/", {"sections": {"trailers": enabled}}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertIs(response.data["sections"]["trailers"], enabled)
            self.assertEqual(self.client.get("/api/trailers/").status_code, code)
            self.assertEqual(any(row["code"] == "heavy-trailers" for row in available_categories()), enabled)
        listing.refresh_from_db()
        self.assertTrue(listing.is_published)

    def test_inventory_contains_only_published_matching_rows(self):
        baseline = {"title": "کفی نمونه", "kind": "flatbed", "condition": "new"}
        TrailerListing.objects.create(reference="draft", **baseline)
        TrailerListing.objects.create(reference="public", is_published=True, deck_length_mm=13500, **baseline)
        TrailerListing.objects.create(reference="coil", is_published=True, title="رول‌بر نمونه", kind="coil", condition="used")

        response = self.client.get("/api/trailers/", {"kind": "flatbed", "condition": "new"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        result = response.data["results"][0]
        self.assertEqual((result["reference"], result["deck_length_mm"]), ("public", 13500))
        self.assertNotIn("is_published", result)
        self.assertEqual(self.client.post("/api/trailers/", baseline, format="json").status_code, 405)

    def test_admin_can_manage_listings(self):
        admin = get_user_model().objects.create_superuser(username="trailer-admin")
        self.client.force_login(admin)
        response = self.client.get("/django-admin/products/trailerlisting/add/")
        self.assertEqual(response.status_code, 200)

    def test_trailer_requests_use_existing_inquiry_items_and_whole_units(self):
        category = next(row for row in available_categories() if row["code"] == "heavy-trailers")
        self.assertEqual(category["default_unit"], "piece")
        item = {"category_code": category["code"], "specification": "کفی، کد T-01", "quantity": "۲", "unit": "piece"}
        self.assertTrue(RequestedItemSerializer(data=item).is_valid())
        self.assertFalse(RequestedItemSerializer(data={**item, "quantity": "1.5"}).is_valid())
        self.assertFalse(RequestedItemSerializer(data={**item, "unit": "kg"}).is_valid())
