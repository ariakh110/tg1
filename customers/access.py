"""Shared scope for CRM operators, including deferred sends."""

from django.db.models import Q

from accounts.models import RoleCode, SCOPED_CRM_ROLES
from .models import Customer, CustomerActivity, CustomerAssignmentHistory


def effective_mobile_role(user):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return RoleCode.ADMIN
    roles = set(user.roles.filter(is_active=True).values_list("role", flat=True))
    for role in SCOPED_CRM_ROLES:
        if role in roles:
            return role
    return RoleCode.ADMIN if user.is_staff or RoleCode.ADMIN in roles else None


def customer_scope(user, role=None):
    role = role or effective_mobile_role(user)
    customers = Customer.objects.all()
    if role == RoleCode.ADMIN:
        return customers
    if role == RoleCode.CRM_SALES:
        return customers.filter(assigned_to=user)
    if role == RoleCode.MARKETER:
        # Legacy unassigned leads remain visible only if the creator is the sole
        # recorded operator and no assignment has superseded that ownership.
        assignments = CustomerAssignmentHistory.objects.values("customer_id")
        other_activity = CustomerActivity.objects.filter(customer_id__isnull=False, created_by__isnull=False).exclude(created_by=user).values("customer_id")
        legacy = Q(assigned_to__isnull=True, created_by=user) & ~Q(pk__in=assignments) & ~Q(pk__in=other_activity)
        return customers.filter(Q(assigned_to=user) | legacy)
    return customers.none()
