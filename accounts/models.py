import uuid

from django.db import models
from django.conf import settings
from django.utils.translation import gettext_lazy as _

User = settings.AUTH_USER_MODEL

class Profile(models.Model):
    class Role(models.TextChoices):
        BUYER = "BUYER", _("خریدار")
        SELLER = "SELLER", _("فروشنده")
        BOTH = "BOTH", _("هر دو")

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER)
    phone = models.CharField(max_length=40, blank=True, null=True)
    country = models.CharField(max_length=100, blank=True, null=True)
    language = models.CharField(max_length=10, blank=True, null=True, default="fa")
    company_requested = models.BooleanField(default=False)  # کاربر درخواست تبدیل به فروشنده داده
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # optional fields for KYC
    vat_number = models.CharField(max_length=100, blank=True, null=True)
    business_registration_document = models.FileField(upload_to="kyc_docs/", null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"


class VerificationResend(models.Model):
    """Track resend attempts per user to enforce a simple rate limit.

    Fields:
    - user: FK to the User
    - count: number of resends within the window
    - window_start: when the current window started
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='verification_resend')
    count = models.PositiveIntegerField(default=0)
    window_start = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Resend({self.user.username})={self.count} since {self.window_start}"


class RoleCode(models.TextChoices):
    BUYER = "BUYER", _("Buyer")
    SELLER = "SELLER", _("Seller")
    WAREHOUSE_MANAGER = "WAREHOUSE_MANAGER", _("Warehouse Manager")
    CUTTER = "CUTTER", _("Cutter")
    DRIVER = "DRIVER", _("Driver")
    CARRIER = "CARRIER", _("Carrier")
    QC = "QC", _("Quality Control")
    STRUCTURAL_DESIGNER = "STRUCTURAL_DESIGNER", _("Structural Designer")
    ADMIN = "ADMIN", _("Admin")
    MARKETER = "MARKETER", _("Marketer")
    CRM_SALES = "CRM_SALES", _("CRM Sales")


SCOPED_CRM_ROLES = (RoleCode.CRM_SALES, RoleCode.MARKETER)


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="roles")
    role = models.CharField(max_length=32, choices=RoleCode.choices)
    is_active = models.BooleanField(default=False)
    assigned_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("user", "role")

    def __str__(self):
        return f"{self.user} - {self.role}"


class KYCStatus(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    APPROVED = "APPROVED", _("Approved")
    REJECTED = "REJECTED", _("Rejected")


class KYCRequest(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="kyc_requests")
    requested_roles = models.JSONField(default=list)
    status = models.CharField(max_length=16, choices=KYCStatus.choices, default=KYCStatus.PENDING)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.TextField(blank=True)

    class Meta:
        ordering = ("-submitted_at",)

    def __str__(self):
        return f"KYCRequest({self.user})={self.status}"


class KYCDocument(models.Model):
    kyc_request = models.ForeignKey(KYCRequest, on_delete=models.CASCADE, related_name="documents")
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to="kyc_docs/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"KYCDocument({self.kyc_request_id}) - {self.name}"


class PhoneLoginIdentity(models.Model):
    phone = models.CharField(max_length=11, unique=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='phone_login')
    verified_at = models.DateTimeField(auto_now_add=True)


class PhoneLoginChallenge(models.Model):
    delivery_channel = models.CharField(max_length=8, default="sms", choices=[("sms", "SMS"), ("bale", "Bale")])
    phone = models.CharField(max_length=11, unique=True)
    request_id = models.UUIDField(unique=True)
    code_hash = models.CharField(max_length=255)
    expires_at = models.DateTimeField()
    last_sent_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    sent = models.BooleanField(default=False)
    consumed = models.BooleanField(default=False)
    bind_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE)


class DeviceSession(models.Model):
    """Server-side authority for a JWT pair or a Django login."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=8)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    device = models.CharField(max_length=80, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=80, blank=True)
    country = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )

    class Meta:
        indexes = [models.Index(fields=["user", "revoked_at", "expires_at"])]
