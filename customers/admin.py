from django import forms
from django.contrib import admin

from accounts.models import RoleCode, SCOPED_CRM_ROLES

from .contact_cards import _extra_phone, mobile_number
from .models import (
    CrmContactCardTelegramBinding,
    CrmOpportunity,
    CrmOpportunityStageHistory,
    CrmSyncEvent,
    Customer,
    CustomerActivity,
    CustomerTransaction,
)


def _crm_sales_only(user):
    return bool(
        user.is_authenticated
        and not user.is_superuser
        and user.roles.filter(role__in=SCOPED_CRM_ROLES, is_active=True).exists()
    )


class CrmAdminRoleGuard:
    """CRM sales staff must use the scoped mobile CRM API, never global Django admin."""

    def has_module_permission(self, request):
        return not _crm_sales_only(request.user) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return not _crm_sales_only(request.user) and super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return not _crm_sales_only(request.user) and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return not _crm_sales_only(request.user) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return not _crm_sales_only(request.user) and super().has_delete_permission(request, obj)


class CustomerTransactionInline(admin.TabularInline):
    model = CustomerTransaction
    extra = 0
    fields = ("kind", "amount", "description", "occurred_at", "created_at")
    readonly_fields = ("created_at",)


class CustomerActivityInline(admin.TabularInline):
    model = CustomerActivity
    extra = 0
    fields = ("kind", "body", "occurred_at", "follow_up_at", "follow_up_note", "follow_up_done")
    readonly_fields = ("created_at",)


class CrmOpportunityInline(admin.TabularInline):
    model = CrmOpportunity
    extra = 0
    fields = ("title", "stage", "source_type", "expected_value_irr", "owner", "updated_at")
    readonly_fields = ("updated_at",)


@admin.register(Customer)
class CustomerAdmin(CrmAdminRoleGuard, admin.ModelAdmin):
    list_display = ("name", "phone", "company", "city", "stage", "source", "balance_display", "is_active", "updated_at")
    list_filter = ("stage", "source", "decision_role", "is_active", "province", "city")
    search_fields = ("name", "phone", "company", "job_title")
    filter_horizontal = ("product_interests",)
    inlines = [CrmOpportunityInline, CustomerActivityInline, CustomerTransactionInline]

    @admin.display(description="مانده (تومان)")
    def balance_display(self, obj):
        return f"{obj.balance:,}"


@admin.register(CustomerTransaction)
class CustomerTransactionAdmin(CrmAdminRoleGuard, admin.ModelAdmin):
    list_display = ("customer", "kind", "amount", "description", "occurred_at", "created_at")
    list_filter = ("kind",)
    search_fields = ("customer__name", "customer__phone", "description")
    autocomplete_fields = ("customer",)


@admin.register(CustomerActivity)
class CustomerActivityAdmin(CrmAdminRoleGuard, admin.ModelAdmin):
    list_display = ("customer", "kind", "occurred_at", "follow_up_at", "follow_up_done", "created_at")
    list_filter = ("kind", "follow_up_done")
    search_fields = ("customer__name", "customer__phone", "body", "follow_up_note")
    autocomplete_fields = ("customer",)


class CrmOpportunityStageHistoryInline(admin.TabularInline):
    model = CrmOpportunityStageHistory
    extra = 0
    can_delete = False
    fields = ("from_stage", "to_stage", "event", "reason", "actor_user", "created_at")
    readonly_fields = fields


@admin.register(CrmOpportunity)
class CrmOpportunityAdmin(CrmAdminRoleGuard, admin.ModelAdmin):
    list_display = (
        "title",
        "customer",
        "stage",
        "source_type",
        "expected_value_irr",
        "owner",
        "updated_at",
    )
    list_filter = ("stage", "source_type", "is_active")
    search_fields = ("title", "customer__name", "customer__phone", "source_id")
    autocomplete_fields = ("customer", "owner")
    inlines = [CrmOpportunityStageHistoryInline]


@admin.register(CrmOpportunityStageHistory)
class CrmOpportunityStageHistoryAdmin(CrmAdminRoleGuard, admin.ModelAdmin):
    list_display = ("opportunity", "from_stage", "to_stage", "event", "actor_user", "created_at")
    list_filter = ("to_stage", "event")
    search_fields = ("opportunity__title", "event_key", "reason")
    readonly_fields = (
        "opportunity",
        "from_stage",
        "to_stage",
        "event",
        "event_key",
        "reason",
        "actor_user",
        "metadata",
        "created_at",
    )


@admin.register(CrmSyncEvent)
class CrmSyncEventAdmin(CrmAdminRoleGuard, admin.ModelAdmin):
    list_display = ("source_type", "source_id", "status", "attempts", "processed_at", "updated_at")
    list_filter = ("source_type", "status")
    search_fields = ("source_id", "event_key", "last_error")
    readonly_fields = (
        "source_type",
        "source_id",
        "event_key",
        "status",
        "attempts",
        "last_error",
        "payload",
        "processed_at",
        "created_at",
        "updated_at",
    )


class ContactCardTelegramBindingForm(forms.ModelForm):
    class Meta:
        model = CrmContactCardTelegramBinding
        fields = ("customer", "phone", "chat_id", "is_active")

    def clean(self):
        data = super().clean()
        customer = data.get("customer")
        phone = mobile_number(data.get("phone"))
        chat_id = data.get("chat_id")
        if not phone or customer and phone not in {
            mobile_number(customer.phone), *(_extra_phone(entry) for entry in customer.extra_phones or []),
        }:
            self.add_error("phone", "شماره باید یکی از شماره‌های همین پرونده باشد.")
        else:
            data["phone"] = phone
        if chat_id is not None and not 0 < chat_id < 2**52:
            self.add_error("chat_id", "شناسهٔ چت خصوصی معتبر نیست.")
        return data


@admin.register(CrmContactCardTelegramBinding)
class ContactCardTelegramBindingAdmin(admin.ModelAdmin):
    form = ContactCardTelegramBindingForm
    list_display = ("customer", "phone", "is_active", "verified_by", "verified_at")
    readonly_fields = ("verified_by", "verified_at")
    search_fields = ("phone", "customer__name")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_add_permission = has_module_permission
    has_change_permission = has_view_permission
    has_delete_permission = has_view_permission

    def save_model(self, request, obj, form, change):
        obj.verified_by = request.user
        super().save_model(request, obj, form, change)
