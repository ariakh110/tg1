from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import DeviceSession, RoleCode, UserRole


class DeviceSessionTests(APITestCase):
    def setUp(self):
        cache.clear()
        users = get_user_model().objects
        self.admin = users.create_superuser("device-root", password="test-pass")
        self.marketer = users.create_user("device-marketer", password="test-pass")
        UserRole.objects.create(user=self.marketer, role=RoleCode.MARKETER, is_active=True)
        self.endpoint = "/api/admin/security/sessions/"
        self.me = "/api/v1/crm/mobile/me/"

    def login(self, user, **extra):
        client = APIClient()
        result = client.post("/api/token/", {"username": user.username, "password": "test-pass"}, format="json", **extra)
        self.assertEqual(result.status_code, 200, result.data)
        client.credentials(HTTP_AUTHORIZATION="Bearer " + result.data["access"])
        return client, result.data

    @override_settings(AUTH_SESSION_TRUSTED_PROXIES=("127.0.0.1",))
    def test_revoke_one_then_all_and_ignore_untrusted_ip(self):
        first, tokens = self.login(self.marketer, REMOTE_ADDR="203.0.113.1", HTTP_X_REAL_IP="8.8.8.8")
        second, second_tokens = self.login(self.marketer, REMOTE_ADDR="127.0.0.1", HTTP_X_REAL_IP="8.8.8.8")
        admin, _ = self.login(self.admin)
        self.assertEqual(first.get(self.endpoint).status_code, 403)
        results = admin.get(self.endpoint).data["results"]
        ids = {row["ip_address"]: row["id"] for row in results if row["user_id"] == self.marketer.id}
        self.assertEqual(set(ids), {"203.0.113.1", "8.8.8.8"})
        self.assertEqual(admin.delete(self.endpoint + ids["203.0.113.1"] + "/").status_code, 200)
        self.assertEqual(first.get(self.me).status_code, 401)
        self.assertEqual(second.get(self.me).status_code, 200)
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)
        self.assertEqual(admin.post(self.endpoint, {"user_id": self.marketer.id}, format="json").data["revoked"], 1)
        self.assertEqual(second.get(self.me).status_code, 401)
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": second_tokens["refresh"]}).status_code, 401)
        self.assertEqual(admin.get(self.endpoint).status_code, 200)

    def test_django_cookie_revoked_and_legacy_token_rejected(self):
        browser = APIClient()
        self.assertTrue(browser.login(username=self.admin.username, password="test-pass"))
        self.assertEqual(browser.get(self.endpoint).status_code, 200)
        admin, _ = self.login(self.admin)
        row = DeviceSession.objects.get(user=self.admin, kind="django")
        self.assertEqual(admin.delete(self.endpoint + str(row.pk) + "/").status_code, 200)
        self.assertIn(browser.get(self.endpoint).status_code, (401, 403))
        old = APIClient()
        old.credentials(HTTP_AUTHORIZATION="Bearer " + str(RefreshToken.for_user(self.admin).access_token))
        self.assertEqual(old.get(self.endpoint).status_code, 401)

    def test_site_wide_logout_is_superuser_only(self):
        admin, _ = self.login(self.admin)
        secondary = get_user_model().objects.create_user("ordinary-admin", password="test-pass")
        UserRole.objects.create(user=secondary, role=RoleCode.ADMIN, is_active=True)
        delegate, _ = self.login(secondary)
        self.assertEqual(delegate.post(self.endpoint, {"scope": "all"}, format="json").status_code, 403)
        self.assertEqual(admin.post(self.endpoint, {"scope": "all"}, format="json").data["revoked"], 2)
        self.assertEqual(delegate.get(self.endpoint).status_code, 401)
