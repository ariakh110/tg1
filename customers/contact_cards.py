"""One-off CRM contact cards with separate phone destinations and a durable outbox."""

import hashlib
import logging
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from messaging.models import MessagingSettings, OutboundMessage
from messaging.providers import kavenegar, telegram
from messaging.sms_receipts import kavenegar_messages, record_sms_status
from messaging.service import send_bale, send_sms

from .models import CrmContactCardDelivery, CrmContactCardRequest, CrmContactCardTelegramBinding, CrmContactChannel, Customer

logger = logging.getLogger(__name__)
CARD_PHONE = "09132751779"
CARD_URL = "https://kavehmetal.com/contact"
DEFAULT_CARD_TEXT = f"کاوه‌متال | راه‌های ارتباطی\n{CARD_PHONE}\n{CARD_URL}"
SMS_FAILURE_DETAIL = {
    6: "خطا در خط ارسال",
    11: "به گیرنده نرسید",
    13: "ارسال لغو شد",
    14: "کاوه‌نگار پیام را مسدود گزارش کرد",
}
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def mobile_number(value):
    raw = str(value or "").strip().translate(DIGITS)
    if not re.fullmatch(r"[+0-9 ()-]+", raw):
        return ""
    digits = re.sub(r"[^0-9]", "", raw)
    for prefix in ("0098", "98"):
        if digits.startswith(prefix) and len(digits) == len(prefix) + 10:
            digits = "0" + digits[len(prefix):]
            break
    if re.fullmatch(r"9[0-9]{9}", digits):
        digits = "0" + digits
    return digits if re.fullmatch(r"09[0-9]{9}", digits) else ""


def card_text():
    return MessagingSettings.load().crm_contact_card_text.strip() or DEFAULT_CARD_TEXT


def public_links():
    messaging = MessagingSettings.load()
    entries = [
        ("telegram", settings.CRM_CARD_TELEGRAM_URL or messaging.market_telegram_channel_url, {"t.me", "telegram.me"}),
        ("bale", settings.CRM_CARD_BALE_URL or messaging.market_bale_channel_url, {"ble.ir", "web.bale.ai"}),
        ("whatsapp", settings.CRM_CARD_WHATSAPP_URL or f"https://wa.me/98{CARD_PHONE[1:]}",
         {"wa.me", "whatsapp.com", "api.whatsapp.com", "chat.whatsapp.com"}),
    ]
    links = {}
    for key, url, hosts in entries:
        try:
            parsed = urlsplit(url)
            if parsed.scheme == "https" and parsed.hostname in hosts and not parsed.username and not parsed.password:
                links[key] = url
        except ValueError:
            pass
    return links


def telegram_ready():
    return bool(
        getattr(settings, "CRM_CARD_TELEGRAM_TOKEN", "")
        and getattr(settings, "CRM_CARD_TELEGRAM_WEBHOOK_SECRET", "")
        and re.fullmatch(r"[A-Za-z0-9_]{5,32}", getattr(settings, "CRM_CARD_TELEGRAM_BOT", ""))
    )


CARD_CHANNELS = ("sms", "telegram", "whatsapp", "bale", "rubika")
CHAT_HOSTS = {"bale": {"ble.ir"}, "rubika": {"rubika.ir"}}


class ContactDestinationSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=CARD_CHANNELS)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    chat_url = serializers.URLField(max_length=350, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        channel, url = attrs["channel"], attrs["chat_url"]
        if url:
            parsed = urlsplit(url)
            if (
                channel not in CHAT_HOSTS or parsed.scheme != "https"
                or parsed.netloc.lower() not in CHAT_HOSTS[channel]
                or parsed.query or parsed.fragment
                or not re.fullmatch(r"/[A-Za-z0-9_][A-Za-z0-9_.-]{1,63}/?", parsed.path)
            ):
                raise serializers.ValidationError({"chat_url": "لینک مستقیم و معتبر چت را وارد کنید."})
        elif channel == "rubika":
            raise serializers.ValidationError({"chat_url": "برای روبیکا لینک چت لازم است."})
        number = mobile_number(attrs["phone"])
        if not number and (attrs["phone"] or not url):
            raise serializers.ValidationError({"phone": "شمارهٔ موبایل معتبر لازم است."})
        attrs["phone"] = number
        return attrs


class ContactCardSerializer(serializers.Serializer):
    destinations = ContactDestinationSerializer(many=True, required=False, allow_empty=False, max_length=5)
    text = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    sms_phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    messenger = serializers.ChoiceField(choices=["none", "telegram", "whatsapp"], required=False, default="none")
    messenger_phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    confirmed = serializers.BooleanField()
    save_numbers = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if not attrs["confirmed"]:
            raise serializers.ValidationError("درخواست مشتری برای مقصدهای انتخابی را تأیید کنید.")
        if "destinations" not in attrs:
            legacy = [{"channel": "sms", "phone": attrs["sms_phone"]}]
            if attrs["messenger"] != "none":
                legacy.append({"channel": attrs["messenger"], "phone": attrs["messenger_phone"]})
            serializer = ContactDestinationSerializer(data=legacy, many=True)
            serializer.is_valid(raise_exception=True)
            attrs["destinations"] = serializer.validated_data
        channels = [destination["channel"] for destination in attrs["destinations"]]
        if len(set(channels)) != len(channels):
            raise serializers.ValidationError({"destinations": "هر کانال را یک بار انتخاب کنید."})
        return attrs


class ManualContactCardSerializer(ContactCardSerializer):
    request_key = serializers.UUIDField()


def _extra_phone(entry):
    if isinstance(entry, dict):
        return mobile_number(entry.get("phone") or entry.get("number") or entry.get("value"))
    return mobile_number(entry)


def _extra_entries(entries):
    return entries if isinstance(entries, list) else []


def destination_exists(phones, exclude_customer=None):
    if not phones:
        return False
    others = Customer.objects.exclude(pk=exclude_customer)
    variants = {value for phone in phones for value in (phone, f"98{phone[1:]}", f"+98{phone[1:]}", f"0098{phone[1:]}", phone[1:])}
    return others.filter(phone__in=variants).exists() or any(
        _extra_phone(entry) in phones
        for entries in others.exclude(extra_phones=[]).values_list("extra_phones", flat=True).iterator()
        for entry in _extra_entries(entries)
    )


def _problem(customer, phones, channels):
    if not customer.is_active:
        return "مشتری غیرفعال است."
    if destination_exists(phones - {""}, customer.pk):
        return "یکی از شماره‌ها به پروندهٔ دیگری وصل است."
    if CrmContactChannel.objects.filter(customer=customer, channel__in=channels, consent="revoked").exists():
        return "دریافت پیام در یکی از مسیرهای انتخابی لغو شده است."
    return ""


def _actor_can(actor, customer):
    from .access import customer_scope
    return customer_scope(actor).filter(pk=customer.pk).exists()


def _bale_allowed(customer, phone):
    return mobile_number(customer.phone) == phone and CrmContactChannel.objects.filter(
        customer=customer, channel="bale", consent=CrmContactChannel.CONSENT_GRANTED,
    ).exists()


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _sms_messages(customer_id, card_ids):
    if not customer_id:
        return {}
    messages = kavenegar_messages().filter(customer_id=customer_id, meta__contact_card_id__in=card_ids)
    return {msg.meta["contact_card_id"]: msg for msg in reversed(list(messages))}


def _delivery_data(row, sms):
    data = {"channel": row.channel, "phone": row.phone, "status": row.status}
    if row.chat_url and row.status == "draft":
        data["chat_url"] = row.chat_url
    if row.channel != "sms":
        return data
    if row.status == "sent":
        data["status"] = "accepted"
    if not sms or sms.recipient != row.phone:
        return data
    if sms.provider_message_id:
        data["provider_reference"] = sms.provider_message_id
    code = (sms.meta or {}).get("kavenegar_status")
    if sms.status == OutboundMessage.STATUS_DELIVERED:
        data["receipt_status"] = "delivered"
    elif code == 100:
        data["receipt_status"] = "reference_unknown"
    elif sms.status == OutboundMessage.STATUS_FAILED and sms.provider_message_id:
        data["receipt_status"] = "undelivered"
        if code in SMS_FAILURE_DETAIL:
            data["receipt_detail"] = SMS_FAILURE_DETAIL[code]
    elif code in (4, 5):
        data["receipt_status"] = "sent_to_carrier"
    elif code in (1, 2):
        data["receipt_status"] = "provider_queued"
    return data


def card_data(card, *, include_text=True, sms_messages=None):
    if sms_messages is None:
        sms_messages = _sms_messages(card.customer_id, [card.pk])
    sms = sms_messages.get(card.pk)
    return {
        "id": card.pk,
        "created_at": card.created_at,
        **({"text": card.text} if include_text else {}),
        "deliveries": [_delivery_data(row, sms) for row in card.deliveries.all()],
    }


def card_history(customer, user):
    if not _actor_can(user, customer):
        return []
    cards = list(customer.contact_cards.prefetch_related("deliveries").order_by("-pk")[:20])
    messages = _sms_messages(customer.pk, [card.pk for card in cards])
    return [card_data(card, sms_messages=messages) for card in cards]


def refresh_card_sms_receipt(card):
    delivery = card.deliveries.filter(channel="sms").first()
    sms = _sms_messages(card.customer_id, [card.pk]).get(card.pk)
    if not delivery or not sms or sms.recipient != delivery.phone or not sms.provider_message_id:
        raise serializers.ValidationError({"contact_card": "هنوز شناسهٔ پیامک از کاوه‌نگار ثبت نشده است."})
    if sms.status == OutboundMessage.STATUS_DELIVERED or (
        sms.status == OutboundMessage.STATUS_FAILED and (sms.meta or {}).get("kavenegar_status") != 100
    ):
        return card_data(card, sms_messages={card.pk: sms})
    cfg = MessagingSettings.load()
    if not cfg.kavenegar_api_key:
        raise serializers.ValidationError({"contact_card": "کلید کاوه‌نگار در تنظیمات پنل وارد نشده است."})
    now = timezone.now()
    # Claim the lookup across workers without holding locks during network I/O.
    if not OutboundMessage.objects.filter(
        pk=sms.pk, updated_at__lt=now - timedelta(seconds=30),
    ).update(updated_at=now):
        raise serializers.ValidationError({"contact_card": "برای استعلام دوبارهٔ همین پیامک، ۳۰ ثانیه صبر کن."})
    result = kavenegar.get_status(cfg.kavenegar_api_key, sms.provider_message_id)
    entry = result.raw.get("entry") or {}
    if (
        not result.ok
        or not isinstance(entry, dict)
        or str(entry.get("messageid")) != sms.provider_message_id
        or not record_sms_status(sms.pk, entry.get("status"))
    ):
        raise serializers.ValidationError({"contact_card": "کاوه‌نگار وضعیت قابل تأیید برای این پیامک برنگرداند."})
    return card_data(card)


@transaction.atomic
def create_card(*, key, actor, payload, customer=None, capture=None):
    existing = CrmContactCardRequest.objects.filter(key=key).first()
    if existing:
        if existing.actor_id != actor.pk or existing.customer_id != (customer.pk if customer else None):
            raise PermissionDenied()
        return existing
    destinations = payload["destinations"]
    phones = {destination["phone"] for destination in destinations} - {""}
    channels = {destination["channel"] for destination in destinations}
    if customer:
        if not _actor_can(actor, customer):
            raise PermissionDenied()
        problem = _problem(customer, phones, channels)
        if problem:
            raise serializers.ValidationError({"contact_card": problem})
        if any(d["channel"] == "bale" and not d["chat_url"] and not _bale_allowed(customer, d["phone"]) for d in destinations):
            raise serializers.ValidationError({"contact_card": "برای ارسال بله از سفیر، رضایت ثبت‌شده و شمارهٔ اصلی لازم است. یا لینک چت بله را وارد کنید."})
    elif payload["save_numbers"]:
        # A reviewed call cannot silently modify the eventual customer's profile.
        payload = {**payload, "save_numbers": False}

    card, created = CrmContactCardRequest.objects.get_or_create(
        key=key, defaults={"customer": customer, "capture": capture, "actor": actor, "text": payload["text"] or card_text()}
    )
    if not created:
        if card.actor_id != actor.pk or card.customer_id != (customer.pk if customer else None):
            raise PermissionDenied()
        return card
    initial = "queued" if customer else "review"
    CrmContactCardDelivery.objects.bulk_create([
        CrmContactCardDelivery(request=card, status=initial, **destination)
        for destination in destinations
    ])
    if customer:
        if payload["save_numbers"]:
            entries = _extra_entries(customer.extra_phones)
            known = {mobile_number(customer.phone), *(_extra_phone(entry) for entry in entries)}
            additions = sorted(phones - known)
            if additions:
                customer.extra_phones = entries + [{"phone": number, "label": "خط دیگر"} for number in additions]
                customer.save(update_fields=["extra_phones", "updated_at"])
        _ready_deliveries(card)
    return card


def _ready_deliveries(card):
    CrmContactCardDelivery.objects.filter(request=card, channel="sms").update(status="queued")
    card.deliveries.filter(channel__in=("whatsapp", "rubika")).update(status="draft")
    card.deliveries.filter(channel="bale").exclude(chat_url="").update(status="draft")
    for row in card.deliveries.filter(channel="bale", chat_url=""):
        row.status = "queued" if _bale_allowed(card.customer, row.phone) else "blocked"
        row.save(update_fields=["status", "updated_at"])
    tg = CrmContactCardDelivery.objects.filter(request=card, channel="telegram").first()
    if not tg:
        return
    if not telegram_ready():
        tg.status = "draft"
    else:
        binding = CrmContactCardTelegramBinding.objects.filter(
            customer=card.customer, phone=tg.phone, is_active=True, chat_id__gt=0,
        ).first()
        if binding:
            tg.status, tg.chat_id = "queued", str(binding.chat_id)
        elif card.deliveries.filter(channel="sms").exists():
            token = "card_" + secrets.token_urlsafe(24)
            bot = settings.CRM_CARD_TELEGRAM_BOT
            tg.status = "waiting_sms"
            tg.invite_digest = _digest(token)
            tg.invite_for_sms = f"https://t.me/{bot}?start={token}"
        else:
            tg.status = "draft"
    tg.save(update_fields=["status", "chat_id", "invite_digest", "invite_for_sms", "updated_at"])


def release_reviewed_card(capture, customer):
    card = CrmContactCardRequest.objects.select_for_update().filter(capture=capture, customer__isnull=True).first()
    if not card:
        return
    destinations = list(card.deliveries.values_list("channel", "phone"))
    phones = {phone for _, phone in destinations if phone}
    channels = {channel for channel, _ in destinations}
    card.customer = customer
    card.save(update_fields=["customer"])
    known = {mobile_number(customer.phone), *(_extra_phone(entry) for entry in _extra_entries(customer.extra_phones))} - {""}
    if mobile_number(capture.phone) not in known or not _actor_can(card.actor, customer) or _problem(customer, phones, channels):
        card.deliveries.update(status="blocked")
    else:
        _ready_deliveries(card)


def cancel_reviewed_card(capture):
    CrmContactCardRequest.objects.filter(capture=capture, customer__isnull=True).delete()


@transaction.atomic
def claim_invite(token, chat_id):
    row = CrmContactCardDelivery.objects.select_for_update().filter(
        channel="telegram", status="waiting_bot", invite_digest=_digest(token),
        invite_expires_at__gt=timezone.now(),
    ).first()
    if not row:
        return
    row.chat_id = str(chat_id)
    row.status = "queued"
    row.invite_digest = None
    row.save(update_fields=["chat_id", "status", "invite_digest", "updated_at"])


@transaction.atomic
def _claim(delivery_id):
    row = CrmContactCardDelivery.objects.select_for_update().filter(pk=delivery_id, status="queued").first()
    if not row:
        return None
    card = row.request
    if not card.customer or not _actor_can(card.actor, card.customer) or _problem(card.customer, {row.phone}, {row.channel}):
        row.status = "blocked"
        row.save(update_fields=["status", "updated_at"])
        if row.channel == "sms":
            card.deliveries.filter(status="waiting_sms").update(status="blocked", invite_for_sms="", invite_digest=None)
        return None
    if row.channel == "bale" and not _bale_allowed(card.customer, row.phone):
        row.status = "blocked"
        row.save(update_fields=["status", "updated_at"])
        return None
    if row.channel == "telegram" and (not telegram_ready() or not row.chat_id):
        row.status = "unavailable"
        row.save(update_fields=["status", "updated_at"])
        return None
    if row.channel == "telegram" and row.invite_expires_at is None:
        # A direct binding can be revoked while the message is in the queue.
        if not CrmContactCardTelegramBinding.objects.filter(
            customer=card.customer, phone=row.phone, is_active=True, chat_id=int(row.chat_id),
        ).exists():
            row.status = "blocked"
            row.save(update_fields=["status", "updated_at"])
            return None
    row.status = "sending"
    row.save(update_fields=["status", "updated_at"])
    return row


def dispatch_contact_cards(limit=3):
    now = timezone.now()
    with transaction.atomic():
        stale = CrmContactCardDelivery.objects.filter(status="sending", updated_at__lt=now - timedelta(minutes=10))
        CrmContactCardDelivery.objects.filter(
            request_id__in=stale.filter(channel="sms").values("request_id"), status="waiting_sms",
        ).update(status="unknown", invite_for_sms="", invite_digest=None)
        stale.update(status="unknown", updated_at=now)
    CrmContactCardDelivery.objects.filter(status="waiting_bot", invite_expires_at__lte=now).update(status="expired", invite_digest=None)
    ids = list(CrmContactCardDelivery.objects.filter(status="queued").order_by("pk").values_list("pk", flat=True)[:limit])
    for pk in ids:
        row = _claim(pk)
        if not row:
            continue
        card = row.request
        status, reference = "unknown", ""
        try:
            if row.channel == "sms":
                invite = card.deliveries.filter(channel="telegram", status="waiting_sms").first()
                text = card.text
                if invite and invite.invite_for_sms:
                    text = f"{text}\nشروع تلگرام: {invite.invite_for_sms}"
                result = send_sms(
                    row.phone, text, customer=card.customer, created_by=card.actor,
                    log_activity=False, meta={"contact_card_id": card.pk},
                )
                reference = str(result.provider_message_id or "")[:80]
                if reference and result.status in (
                    OutboundMessage.STATUS_SENT, OutboundMessage.STATUS_QUEUED, OutboundMessage.STATUS_DELIVERED,
                ):
                    status = "accepted"
                elif result.status == OutboundMessage.STATUS_SKIPPED:
                    status = "unavailable"
            elif row.channel == "bale":
                result = send_bale(
                    row.phone, card.text, customer=card.customer, created_by=card.actor,
                    log_activity=False, request_id=f"crm-card-{row.pk}", meta={"contact_card_id": card.pk},
                )
                reference = str(result.provider_message_id or "")[:80]
                if reference and result.status in (OutboundMessage.STATUS_SENT, OutboundMessage.STATUS_QUEUED):
                    status = "accepted"
                elif result.status == OutboundMessage.STATUS_SKIPPED:
                    status = "unavailable"
            elif row.channel == "telegram":
                response = telegram.send_message(settings.CRM_CARD_TELEGRAM_TOKEN, row.chat_id, card.text)
                if response.ok and response.message_id:
                    status, reference = "sent", str(response.message_id)[:80]
        except Exception:
            logger.warning("Contact card delivery %s could not be confirmed", pk)
        with transaction.atomic():
            updated = CrmContactCardDelivery.objects.filter(pk=pk, status="sending").update(
                status=status, reference=reference, updated_at=timezone.now()
            )
            if updated and row.channel == "sms":
                invites = card.deliveries.filter(status="waiting_sms")
                if status == "accepted":
                    invites.update(status="waiting_bot", invite_for_sms="", invite_expires_at=timezone.now() + timedelta(days=1))
                elif status == "unavailable":
                    invites.update(status="unavailable", invite_for_sms="", invite_digest=None)
                else:
                    invites.update(status="unknown", invite_for_sms="", invite_digest=None)
    return len(ids)
