import hashlib
import re

from django_filters.rest_framework import DjangoFilterBackend
from django.contrib.auth import get_user_model
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminOrActiveAdminRole, IsFullAdminUser
from customers.models import CrmContactChannel, Customer

from . import service
from .group_consent import GroupBaleConsentSerializer, record_group_bale_consent
from .models import BaleUserBinding, MessagingContactGroup, MessagingSettings, OutboundMessage
from .sms_receipts import kavenegar_messages, record_sms_status
from .serializers import (
    BaleUserBindingSerializer,
    MessagingContactGroupDetailSerializer,
    MessagingContactGroupSerializer,
    MessagingSettingsSerializer,
    OutboundMessageSerializer,
)

MAX_BODY_LEN = 900  # سقفِ کاوه‌نگار برای کلِ متنِ پیامک
MAX_SMS_CAMPAIGN_RECIPIENTS = 2000
MAX_BALE_CAMPAIGN_RECIPIENTS = 200

def _crm_customer_for_phone(raw_phone):
    normalized = service.normalize_phone(raw_phone)
    if len(normalized) != 11 or not normalized.startswith("09"):
        return None
    variants = [
        normalized,
        f"+98{normalized[1:]}",
        f"98{normalized[1:]}",
        f"0098{normalized[1:]}",
    ]
    return Customer.objects.filter(phone__in=variants).order_by("pk").first()


class MessagingSettingsView(APIView):
    """خواندن/به‌روزرسانیِ تنظیماتِ پیام‌رسانی (فقط ادمین)."""

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def get(self, request):
        return Response(MessagingSettingsSerializer(MessagingSettings.load()).data)

    def patch(self, request):
        cfg = MessagingSettings.load()
        serializer = MessagingSettingsSerializer(cfg, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(MessagingSettingsSerializer(cfg).data)


class MessagingSendView(APIView):
    """ارسالِ یک پیامک به یک مشتری (customer_id) یا یک شماره (recipient) — فقط ادمین."""

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        if data.get("confirmed") is not True:
            return Response({"detail": "پیش از ارسال، گیرنده و متن را صریحاً تأیید کنید."}, status=400)
        message = str(data.get("message", "")).strip()[:MAX_BODY_LEN]
        if not message:
            return Response({"detail": "متنِ پیام خالی است."}, status=status.HTTP_400_BAD_REQUEST)

        channel = str(data.get("channel", OutboundMessage.CHANNEL_SMS)).strip() or OutboundMessage.CHANNEL_SMS
        if channel not in (OutboundMessage.CHANNEL_SMS, OutboundMessage.CHANNEL_BALE):
            return Response({"detail": "کانال ارسال نامعتبر است."}, status=status.HTTP_400_BAD_REQUEST)

        customer = None
        recipient = str(data.get("recipient", "")).strip()
        customer_id = data.get("customer_id")
        if customer_id:
            customer = Customer.objects.filter(pk=customer_id).first()
            if not customer:
                return Response({"detail": "مشتری یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
            if not customer.is_active:
                return Response({"detail": "ارسال به مشتری غیرفعال مجاز نیست."}, status=400)
            recipient = customer.phone
        elif recipient:
            customer = _crm_customer_for_phone(recipient)
            if customer:
                if not customer.is_active:
                    return Response({"detail": "ارسال به مشتری غیرفعال مجاز نیست."}, status=400)
                recipient = customer.phone
        if not recipient:
            return Response({"detail": "گیرنده (customer_id یا recipient) لازم است."}, status=status.HTTP_400_BAD_REQUEST)
        expected_recipient = service.normalize_phone(data.get("expected_recipient"))
        if not expected_recipient or expected_recipient != service.normalize_phone(recipient):
            return Response(
                {"detail": "شماره پس از تأیید تغییر کرده است؛ گیرنده را دوباره بررسی و ارسال را تأیید کن."},
                status=status.HTTP_409_CONFLICT,
            )
        if customer:
            permission = CrmContactChannel.objects.filter(customer=customer, channel=channel).first()
            if permission and not permission.manual_send_allowed:
                detail = (
                    "ارتباط با مشتری در این کانال غیرمجاز شده است."
                    if permission.consent == CrmContactChannel.CONSENT_REVOKED
                    else "شمارهٔ اصلی تغییر کرده است. پیش از ارسال، اجازهٔ این کانال را بررسی و ثبت کنید."
                )
                return Response({"detail": detail}, status=status.HTTP_403_FORBIDDEN)
        if channel == OutboundMessage.CHANNEL_BALE:
            msg = service.send_bale(recipient, message, customer=customer, created_by=request.user)
        else:
            msg = service.send_sms(recipient, message, customer=customer, created_by=request.user)
        return Response(OutboundMessageSerializer(msg).data, status=status.HTTP_201_CREATED)


def _campaign_audience(data, channel):
    audience = service.resolve_audience(data, channel=channel)
    limit = MAX_BALE_CAMPAIGN_RECIPIENTS if channel == OutboundMessage.CHANNEL_BALE else MAX_SMS_CAMPAIGN_RECIPIENTS
    audience["campaign_limit"] = limit
    if "batch" not in data:
        return audience

    batch = data["batch"]
    if channel != OutboundMessage.CHANNEL_BALE or type(batch) is not int or batch < 1:
        raise ValidationError({"batch": "شماره نوبت ارسال بله معتبر نیست."})
    total = audience["valid_count"]
    batch_count = max(1, (total + limit - 1) // limit)
    if batch > batch_count:
        raise ValidationError({"batch": "این نوبت دیگر وجود ندارد. دوباره پیش‌نمایش بگیرید."})

    full_hash = audience["audience_hash"]
    recipients = sorted(audience["recipients"], key=lambda item: item["phone"])
    recipients = recipients[(batch - 1) * limit:batch * limit]
    return {
        **audience,
        "eligible_count": total,
        "campaign_hash": full_hash,
        "batch": batch,
        "batch_count": batch_count,
        "valid_count": len(recipients),
        "recipients": recipients,
        "audience_hash": hashlib.sha256(f"{full_hash}|batch:{batch}".encode()).hexdigest(),
        "sample": [
            {"customer_id": item["customer"].pk, "name": item["name"], "phone": item["phone"], "sources": item["sources"]}
            for item in recipients[:10]
        ],
    }


class MessagingAudiencePreviewView(APIView):
    """Resolve a campaign audience without sending or creating outbound logs."""

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        channel = str(data.get("channel", OutboundMessage.CHANNEL_SMS)).strip() or OutboundMessage.CHANNEL_SMS
        if channel not in (OutboundMessage.CHANNEL_SMS, OutboundMessage.CHANNEL_BALE):
            return Response({"detail": "کانال ارسال نامعتبر است."}, status=status.HTTP_400_BAD_REQUEST)
        audience = _campaign_audience(data, channel)
        if not audience["selector_count"]:
            return Response(
                {"detail": "حداقل یک مشتری، گروه، دسته محصول یا فیلتر مخاطب انتخاب کنید."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        audience.pop("recipients", None)
        return Response(audience)


class MessagingBulkSendView(APIView):
    """Send one confirmed campaign to resolved customer/group/product audiences."""

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        if data.get("confirmed") is not True:
            return Response({"detail": "پیش از ارسال، مخاطبان و متن کمپین را صریحاً تأیید کنید."}, status=400)
        message = str(data.get("message", "")).strip()[:MAX_BODY_LEN]
        if not message:
            return Response({"detail": "متنِ پیام خالی است."}, status=status.HTTP_400_BAD_REQUEST)

        channel = str(data.get("channel", OutboundMessage.CHANNEL_SMS)).strip() or OutboundMessage.CHANNEL_SMS
        if channel not in (OutboundMessage.CHANNEL_SMS, OutboundMessage.CHANNEL_BALE):
            return Response({"detail": "کانال ارسال نامعتبر است."}, status=status.HTTP_400_BAD_REQUEST)
        audience = _campaign_audience(data, channel)
        if not audience["selector_count"]:
            return Response(
                {"detail": "حداقل یک مشتری، گروه، دسته محصول یا فیلتر مخاطب انتخاب کنید."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not audience["valid_count"]:
            return Response(
                {
                    "detail": "هیچ مخاطب دارای رضایت معتبر برای این کانال یافت نشد.",
                    "consent_excluded_count": audience["consent_excluded_count"],
                    "consent_excluded_by_reason": audience["consent_excluded_by_reason"],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if data.get("expected_audience_hash") != audience["audience_hash"]:
            return Response(
                {"detail": "مخاطبان یا رضایت کانال پس از پیش‌نمایش تغییر کرده‌اند؛ دوباره پیش‌نمایش بگیر."},
                status=status.HTTP_409_CONFLICT,
            )
        campaign_limit = (
            MAX_BALE_CAMPAIGN_RECIPIENTS
            if channel == OutboundMessage.CHANNEL_BALE
            else MAX_SMS_CAMPAIGN_RECIPIENTS
        )
        if audience["valid_count"] > campaign_limit:
            return Response(
                {
                    "detail": f"تعداد گیرندگان از سقف این ارسال ({campaign_limit}) بیشتر است.",
                    "valid_count": audience["valid_count"],
                    "limit": campaign_limit,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        tag = ""
        if channel == OutboundMessage.CHANNEL_SMS:
            tag = str(data.get("kavenegar_tag") or "").strip()
            if not tag:
                group_ids = data.get("group_ids") or []
                group_tags = list(
                    MessagingContactGroup.objects.filter(pk__in=group_ids, is_active=True)
                    .exclude(kavenegar_tag="")
                    .values_list("kavenegar_tag", flat=True)
                    .distinct()
                )
                if len(group_tags) == 1:
                    tag = group_tags[0]
            if tag and not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", tag):
                return Response(
                    {"detail": "تگ کاوه‌نگار فقط می‌تواند شامل حروف انگلیسی، عدد، خط تیره و زیرخط باشد."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        summary = service.send_bulk_recipients(
            audience["recipients"],
            message,
            channel=channel,
            created_by=request.user,
            tag=tag,
        )
        summary.pop("messages", None)  # خلاصه برگردان، نه همهٔ ردیف‌ها
        summary["audience"] = {
            key: audience[key]
            for key in (
                "valid_count", "invalid_count", "duplicate_count", "source_counts",
                "consent_excluded_count", "consent_excluded_by_reason",
            )
        }
        return Response(summary, status=status.HTTP_201_CREATED)


class MessagingContactGroupViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"
    pagination_class = None
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["source", "is_active"]

    def get_queryset(self):
        return MessagingContactGroup.objects.annotate(_member_count=Count("members", distinct=True)).prefetch_related(
            "members__customer"
        )

    def get_serializer_class(self):
        if self.action in ("retrieve", "replace_members"):
            return MessagingContactGroupDetailSerializer
        return MessagingContactGroupSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["post"], url_path="bale-consent", permission_classes=[IsFullAdminUser])
    def bale_consent(self, request, pk=None):
        group = self.get_object()
        if not group.is_active:
            raise ValidationError({"detail": "گروه غیرفعال است."})
        payload = GroupBaleConsentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        return Response(record_group_bale_consent(group, actor=request.user, **payload.validated_data))

    @action(detail=True, methods=["post"], url_path="replace-members")
    def replace_members(self, request, pk=None):
        group = self.get_object()
        data = request.data if isinstance(request.data, dict) else {}
        summary = service.replace_group_members(
            group,
            customer_ids=data.get("customer_ids") or [],
            phones=data.get("phones") or [],
        )
        group.refresh_from_db()
        return Response(
            {
                "group": MessagingContactGroupDetailSerializer(group, context={"request": request}).data,
                "import_summary": summary,
            }
        )


class MessagingNotifyStepView(APIView):
    """ارسالِ پیامکِ یک مرحله از خرید به مشتری (فروشِ مستقیم) — فقط ادمین."""

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        if data.get("confirmed") is not True:
            return Response({"detail": "پیش از ارسال پیام مرحله خرید، آن را صریحاً تأیید کنید."}, status=400)
        customer = Customer.objects.filter(pk=data.get("customer_id")).first()
        if not customer:
            return Response({"detail": "مشتری یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        if not customer.is_active:
            return Response({"detail": "ارسال به مشتری غیرفعال مجاز نیست."}, status=400)
        if service.normalize_phone(data.get("expected_recipient")) != service.normalize_phone(customer.phone):
            return Response({"detail": "شماره مشتری پس از تأیید تغییر کرده است؛ دوباره بررسی کن."}, status=409)
        if not CrmContactChannel.objects.filter(
            customer=customer,
            channel=OutboundMessage.CHANNEL_SMS,
            consent=CrmContactChannel.CONSENT_GRANTED,
        ).exists():
            return Response({"detail": "رضایت پیامک این مشتری ثبت نشده یا لغو شده است."}, status=403)
        step = str(data.get("step", "")).strip()
        if step not in service.PURCHASE_STEPS:
            return Response(
                {"detail": "مرحلهٔ نامعتبر.", "valid_steps": list(service.PURCHASE_STEPS.keys())},
                status=status.HTTP_400_BAD_REQUEST,
            )
        amount = data.get("amount")
        msg = service.notify_purchase_step(
            customer, step, order_no=str(data.get("order_no", "")).strip(),
            amount=int(amount) if amount not in (None, "") else None,
            created_by=request.user,
        )
        return Response(OutboundMessageSerializer(msg).data, status=status.HTTP_201_CREATED)


class MessagingTestAlertView(APIView):
    """ارسالِ یک پیامِ آزمایشی به کانال‌های اطلاع‌رسانیِ ادمین (تلگرام/پیامک) — فقط ادمین.

    برای راستی‌آزماییِ اتصالِ ربات/شماره پس از وارد‌کردنِ توکن و آیدی.
    """

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def post(self, request):
        messages = service.notify_admin(
            "🔔 پیامِ آزمایشی",
            ["این یک پیامِ آزمایشی از پنلِ کاوکس است.", "اگر این را می‌بینی، اطلاع‌رسانی فعال است."],
        )
        return Response(
            {
                "sent": [OutboundMessageSerializer(m).data for m in messages],
                "summary": [f"{m.get_channel_display()} → {m.recipient or '—'}: {m.get_status_display()}" for m in messages],
            },
            status=status.HTTP_201_CREATED,
        )


class _KavenegarWebhook(APIView):
    """پایهٔ وب‌هوک‌های ورودیِ کاوه‌نگار: عمومی (بدونِ لاگین/CSRF)، با کلیدِ مخفی در مسیر."""

    permission_classes = [AllowAny]
    authentication_classes = []  # بدونِ session/CSRF؛ اعتبارسنجی با کلیدِ مخفیِ مسیر

    def _params(self, request):
        data = {}
        if isinstance(getattr(request, "data", None), dict):
            data.update(request.data)
        data.update(request.query_params.dict())
        return data

    def _authorized(self, secret):
        cfg = MessagingSettings.load()
        return bool(cfg.webhook_secret) and secret == cfg.webhook_secret


class KavenegarStatusWebhook(_KavenegarWebhook):
    """دریافتِ رسیدِ وضعیتِ پیامک (Status Callback) و به‌روزرسانیِ لاگ بر اساسِ messageid."""

    def get(self, request, secret):
        return self.post(request, secret)

    def post(self, request, secret):
        if not self._authorized(secret):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        p = self._params(request)
        mid = str(p.get("messageid") or p.get("messageId") or "").strip()
        raw_status = p.get("status")
        if mid and raw_status not in (None, ""):
            for sms in kavenegar_messages().filter(provider_message_id=mid).only("pk"):
                record_sms_status(sms.pk, raw_status)
        return Response({"ok": True})


class KavenegarIncomingWebhook(_KavenegarWebhook):
    """دریافتِ پیامکِ ورودیِ مشتری (Receive Callback) و ثبت روی تایم‌لاینِ مشتریِ متناظر."""

    def get(self, request, secret):
        return self.post(request, secret)

    def post(self, request, secret):
        if not self._authorized(secret):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        p = self._params(request)
        sender = str(p.get("from") or "").strip()
        text = str(p.get("message") or "").strip()
        if sender and text:
            service.log_incoming_sms(sender, text, raw=p)
        return Response({"ok": True})


class BaleSetWebhookView(APIView):
    """ثبتِ آدرسِ وب‌هوکِ بله روی بک‌اند (تا ربات دوطرفه آپدیت‌ها را بگیرد) — فقط ادمین."""

    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"

    def post(self, request):
        from .bale_bot import BOT_COMMANDS
        from .providers import telegram

        cfg = MessagingSettings.load()
        if not (cfg.telegram_bot_token or "").strip():
            return Response({"detail": "اول توکنِ ربات را ذخیره کن."}, status=status.HTTP_400_BAD_REQUEST)
        secret = cfg.webhook_secret
        url = (request.data.get("url") if isinstance(request.data, dict) else "") or ""
        url = url.strip() or f"https://{request.get_host()}/api/messaging/bale/webhook/{secret}/"
        result = telegram.set_webhook(cfg.telegram_bot_token, url, base_url=cfg.telegram_api_base)
        commands_result = None
        if result.ok:
            commands_result = telegram.set_my_commands(
                cfg.telegram_bot_token,
                BOT_COMMANDS,
                base_url=cfg.telegram_api_base,
            )
        info = telegram.get_webhook_info(cfg.telegram_bot_token, base_url=cfg.telegram_api_base)
        return Response(
            {
                "ok": result.ok,
                "url": url,
                "error": result.error,
                "info": info.raw,
                "commands_ok": commands_result.ok if commands_result is not None else False,
                "commands_error": commands_result.error if commands_result is not None else "وب‌هوک ثبت نشد.",
            },
            status=status.HTTP_200_OK if result.ok else status.HTTP_400_BAD_REQUEST,
        )


class BaleWebhookView(APIView):
    """دریافتِ آپدیت‌های ربات بله (عمومی؛ کلیدِ مخفی در مسیر). همیشه ۲۰۰ برمی‌گرداند."""

    permission_classes = [AllowAny]
    authentication_classes = []  # بدونِ session/CSRF؛ اعتبارسنجی با کلیدِ مخفیِ مسیر

    def post(self, request, secret):
        cfg = MessagingSettings.load()
        if not cfg.webhook_secret or secret != cfg.webhook_secret:
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        update = request.data if isinstance(request.data, dict) else {}
        from .bale_bot import handle_update

        handle_update(update)
        return Response({"ok": True})


class BaleUserBindingViewSet(viewsets.ModelViewSet):
    """Manage verified Bale operator identities from the website admin panel."""

    queryset = BaleUserBinding.objects.select_related("user", "verified_by").all()
    serializer_class = BaleUserBindingSerializer
    permission_classes = [IsFullAdminUser]
    admin_section = "messaging"
    pagination_class = None
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["user", "bale_user_id", "is_active"]

    def perform_create(self, serializer):
        serializer.save(verified_by=self.request.user)

    @action(detail=False, methods=["get"])
    def eligible_users(self, request):
        from customers.bale_reminders import can_receive_crm_bale_reminders

        rows = []
        from django.db.models import Q

        from accounts.models import RoleCode

        users = (
            get_user_model()
            .objects.filter(is_active=True)
            .filter(
                Q(is_staff=True)
                | Q(is_superuser=True)
                | Q(roles__is_active=True, roles__role__in=[RoleCode.ADMIN, RoleCode.MARKETER, RoleCode.CRM_SALES])
            )
            .distinct()
            .order_by("username")
        )
        for user in users:
            if not can_receive_crm_bale_reminders(user):
                continue
            rows.append(
                {
                    "id": user.pk,
                    "username": user.get_username(),
                    "display_name": (user.get_full_name() or "").strip() or user.get_username(),
                }
            )
        return Response(rows)


class OutboundMessageViewSet(viewsets.ReadOnlyModelViewSet):
    """لاگِ پیام‌های ارسالی (فقط ادمین) — تازه‌ترین اول، با فیلتر."""

    queryset = OutboundMessage.objects.select_related("customer").all()
    serializer_class = OutboundMessageSerializer
    permission_classes = [IsAdminOrActiveAdminRole]
    admin_section = "messaging"
    pagination_class = None
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["channel", "status", "purpose", "customer"]
