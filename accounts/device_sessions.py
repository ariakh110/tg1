"""Revocable sessions and login metadata."""

from datetime import datetime, timedelta, timezone as utc
from ipaddress import ip_address
from uuid import UUID

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver
from django.utils import timezone
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken

from .models import DeviceSession

SESSION_KEY = "registered_device_session"


def _ip(value):
    try:
        return ip_address(value) if value else None
    except ValueError:
        return None


def _client_ip(request):
    peer = _ip(request.META.get("REMOTE_ADDR"))
    if peer and str(peer) in getattr(settings, "AUTH_SESSION_TRUSTED_PROXIES", ()):
        return _ip(request.META.get("HTTP_X_REAL_IP")) or peer
    return peer


def _location(ip):
    if not ip or not ip.is_global or not getattr(settings, "GEOIP_PATH", ""):
        return "", ""
    try:
        from django.contrib.gis.geoip2 import GeoIP2, GeoIP2Exception
        from geoip2.errors import AddressNotFoundError
    except ImportError:
        return "", ""
    try:
        resolver = GeoIP2()
        try:
            location = resolver.city(str(ip))
        except GeoIP2Exception:
            location = resolver.country(str(ip))
    except (OSError, GeoIP2Exception, AddressNotFoundError):
        return "", ""
    return (location.get("city") or "")[:80], (location.get("country_name") or "")[:80]


def _create(request, user, kind, expiry):
    ip = _client_ip(request)
    city, country = _location(ip)
    agent = request.META.get("HTTP_USER_AGENT", "")[:255]
    lowered = agent.lower()
    device = next((name for marker, name in (
        ("iphone", "iPhone"), ("ipad", "iPad"), ("android", "Android"),
        ("windows", "Windows"), ("macintosh", "macOS"), ("linux", "Linux"),
        ("dart/", "Flutter"),
    ) if marker in lowered), "")
    return DeviceSession.objects.create(
        user=user, kind=kind, ip_address=str(ip) if ip else None,
        device=device, user_agent=agent, city=city, country=country,
        last_seen_at=timezone.now(), expires_at=expiry,
    )


def issue_token_pair(request, user):
    refresh = RefreshToken.for_user(user)
    session = _create(request, user, "jwt", datetime.fromtimestamp(refresh["exp"], tz=utc.utc))
    refresh["sid"] = str(session.pk)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def current_session(user_id, sid, kind, *, touch=False):
    if not sid or not user_id:
        return None
    try:
        key = UUID(str(sid))
    except (ValueError, TypeError):
        return None
    now = timezone.now()
    rows = DeviceSession.objects.filter(
        pk=key, user_id=user_id, kind=kind, revoked_at__isnull=True, expires_at__gt=now,
    )
    row = rows.first()
    if touch and row and row.last_seen_at < now - timedelta(minutes=5):
        rows.filter(last_seen_at=row.last_seen_at).update(last_seen_at=now)
    return row


class DeviceJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not current_session(user.pk, validated_token.get("sid"), "jwt", touch=True):
            raise InvalidToken("Device session expired or revoked.")
        return user


@receiver(user_logged_in)
def track_django_login(sender, request, user, **kwargs):
    if request is not None:
        row = _create(request, user, "django", request.session.get_expiry_date())
        request.session[SESSION_KEY] = str(row.pk)


@receiver(user_logged_out)
def revoke_django_login(sender, request, user, **kwargs):
    if request is not None and user is not None:
        row = current_session(user.pk, request.session.get(SESSION_KEY), "django")
        if row:
            DeviceSession.objects.filter(pk=row.pk, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=user)


class DeviceSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and not current_session(
            request.user.pk, request.session.get(SESSION_KEY), "django", touch=True,
        ):
            logout(request)
        return self.get_response(request)
