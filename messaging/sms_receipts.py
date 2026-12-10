"""Delivery receipts for Kavenegar SMS."""

from django.db import transaction

from .models import MessagingSettings, OutboundMessage


KAVENEGAR_STATUS_MAP = {
    1: OutboundMessage.STATUS_QUEUED,    # در صف ارسال
    2: OutboundMessage.STATUS_QUEUED,    # زمان‌بندی‌شده
    4: OutboundMessage.STATUS_SENT,      # ارسال به مخابرات
    5: OutboundMessage.STATUS_SENT,      # ارسال به مخابرات
    6: OutboundMessage.STATUS_FAILED,    # خطا در ارسال
    10: OutboundMessage.STATUS_DELIVERED,  # رسیده به گیرنده
    11: OutboundMessage.STATUS_FAILED,   # نرسیده به گیرنده
    13: OutboundMessage.STATUS_FAILED,   # لغو شده
    14: OutboundMessage.STATUS_FAILED,   # بلاک‌شده
    100: OutboundMessage.STATUS_FAILED,  # شناسهٔ نامعتبر
}


def kavenegar_messages():
    return OutboundMessage.objects.filter(
        provider__in=[MessagingSettings.PROVIDER_KAVENEGAR, ""], channel=OutboundMessage.CHANNEL_SMS,
    )


def kavenegar_status_code(raw_status):
    value = str(raw_status).strip()
    return int(value) if len(value) <= 3 and value.isascii() and value.isdecimal() else None


@transaction.atomic
def record_sms_status(message_pk, raw_status):
    code = kavenegar_status_code(raw_status)
    mapped = KAVENEGAR_STATUS_MAP.get(code)
    if not mapped:
        return False
    message = kavenegar_messages().select_for_update().filter(pk=message_pk).first()
    if not message:
        return False
    meta = message.meta if isinstance(message.meta, dict) else {}
    if "contact_card_id" not in meta:
        kavenegar_messages().filter(pk=message.pk).update(status=mapped)
        return True

    # Late intermediate updates must not undo an actual delivery receipt.
    if message.status == OutboundMessage.STATUS_DELIVERED or (
        message.status == OutboundMessage.STATUS_FAILED and meta.get("kavenegar_status") != 100
        and mapped != OutboundMessage.STATUS_DELIVERED
    ):
        return True
    if message.status == OutboundMessage.STATUS_SENT and meta.get("kavenegar_status") in (4, 5) and code in (1, 2):
        return True
    message.status = mapped
    message.meta = {**meta, "kavenegar_status": code}
    message.save(update_fields=["status", "meta", "updated_at"])
    return True
