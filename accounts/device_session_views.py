"""Administrator controls for active device sessions."""

from django.contrib.auth import logout
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import PermissionDenied
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .device_sessions import SESSION_KEY
from .models import DeviceSession, RoleCode, UserRole
from .permissions import IsFullAdminUser


def _current_key(request):
    if request.auth is not None:
        return request.auth.get("sid")
    return request.session.get(SESSION_KEY)


def _revoke(request, rows):
    current = _current_key(request)
    current_revoked = bool(current and rows.filter(pk=current).exists())
    total = rows.update(revoked_at=timezone.now(), revoked_by=request.user)
    if current_revoked and request.auth is None:
        logout(request)
    return Response({"revoked": total, "current_revoked": current_revoked})


class LogoutDeviceView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        return _revoke(request, DeviceSession.objects.filter(
            user=request.user, pk=_current_key(request), revoked_at__isnull=True,
        ))


@method_decorator(never_cache, name='dispatch')
class AdminDeviceSessionsView(APIView):
    permission_classes = [IsFullAdminUser]

    def _active(self, request):
        rows = DeviceSession.objects.filter(
            user__is_active=True, revoked_at__isnull=True, expires_at__gt=timezone.now(),
        )
        if not request.user.is_superuser:
            admin_role = UserRole.objects.filter(
                user_id=OuterRef("user_id"), role=RoleCode.ADMIN, is_active=True,
            )
            privileged = Q(user__is_superuser=True) | Q(user__is_staff=True) | Q(Exists(admin_role))
            rows = rows.exclude(privileged & ~Q(user=request.user))
        return rows

    def get(self, request):
        rows = self._active(request).select_related("user").order_by("-last_seen_at", "-pk")
        paginator = PageNumberPagination()
        paginator.page_size = 30
        current = _current_key(request)
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response([{
            "id": str(row.pk), "user_id": row.user_id, "username": row.user.get_username(),
            "device": row.device, "user_agent": row.user_agent, "kind": row.kind,
            "ip_address": row.ip_address, "city": row.city, "country": row.country,
            "created_at": row.created_at, "last_seen_at": row.last_seen_at,
            "expires_at": row.expires_at, "current": str(row.pk) == current,
        } for row in page])

    def delete(self, request, pk):
        rows = self._active(request).filter(pk=pk)
        get_object_or_404(rows)
        return _revoke(request, rows)

    def post(self, request):
        if request.data.get("scope") == "all":
            if not request.user.is_superuser:
                raise PermissionDenied()
            return _revoke(request, self._active(request))
        user_id = serializers.IntegerField(min_value=1).run_validation(request.data.get("user_id"))
        return _revoke(request, self._active(request).filter(user_id=user_id))
