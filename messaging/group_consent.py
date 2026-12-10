"""Record documented Bale permission for explicitly selected group members."""

import hashlib
import json
import re
from collections import Counter

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException
from rest_framework.status import HTTP_409_CONFLICT

from customers.models import CrmContactChannel, Customer

from .models import MessagingContactGroup
from .phones import is_valid_mobile, normalize_phone
from .service import customers_by_normalized_phone


class ConsentPreviewChanged(APIException):
    status_code = HTTP_409_CONFLICT
    default_detail = "عضویت گروه یا وضعیت رضایت تغییر کرده است. دوباره پیش‌نمایش بگیرید."


class GroupBaleConsentSerializer(serializers.Serializer):
    phones = serializers.CharField(max_length=28000)
    evidence = serializers.CharField(max_length=68)
    confirmed = serializers.BooleanField(default=False)
    preview_hash = serializers.RegexField(r"^[0-9a-f]{64}$", required=False)

    def validate_phones(self, value):
        rows = [line.strip() for line in value.splitlines() if line.strip()]
        if not rows or len(rows) > 1000:
            raise serializers.ValidationError("در هر نوبت ۱ تا ۱۰۰۰ شماره وارد کنید.")
        phones = set()
        for row in rows:
            ascii_digits = row.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
            phone = normalize_phone(ascii_digits)
            if not re.fullmatch(r"[+0-9۰-۹٠-٩ ()\t-]+", row) or not is_valid_mobile(phone):
                raise serializers.ValidationError("هر خط باید فقط یک شمارهٔ موبایل معتبر داشته باشد.")
            phones.add(phone)
        return sorted(phones)

    def validate(self, attrs):
        if attrs["confirmed"] and not attrs.get("preview_hash"):
            raise serializers.ValidationError({"preview_hash": "ابتدا پیش‌نمایش ثبت رضایت را بگیرید."})
        return attrs


def _plan(group, phones, evidence, *, lock=False):
    member_names = dict(group.members.filter(phone__in=phones).values_list("phone", "name"))
    matches = customers_by_normalized_phone(member_names, lock=lock)
    ids = [row.pk for rows in matches.values() for row in rows]
    channels = CrmContactChannel.objects.filter(customer_id__in=ids, channel=CrmContactChannel.CHANNEL_BALE)
    if lock:
        channels = channels.select_for_update()
    consents = dict(channels.values_list("customer_id", "consent"))
    counts = Counter()
    snapshot = []
    changes = []
    for phone in phones:
        customers = matches.get(phone, [])
        customer = customers[0] if len(customers) == 1 else None
        if phone not in member_names:
            state = "outside_group"
        elif len(customers) > 1:
            state = "ambiguous"
        elif not customer:
            state = "new_customer"
        elif not customer.is_active:
            state = "inactive"
        else:
            state = consents.get(customer.pk, CrmContactChannel.CONSENT_UNKNOWN)
        snapshot.append((phone, customer.pk if customer else None, state))
        counts[state] += 1
        if state in ("new_customer", CrmContactChannel.CONSENT_UNKNOWN):
            changes.append((phone, member_names[phone], customer))

    digest = hashlib.sha256(json.dumps(
        [group.pk, evidence, snapshot], ensure_ascii=False, separators=(",", ":")
    ).encode()).hexdigest()
    stats = {
        "preview_hash": digest,
        "eligible_count": len(changes),
        "new_customer_count": counts["new_customer"],
        **{f"{state}_count": counts[state] for state in ("granted", "revoked", "inactive", "outside_group", "ambiguous")},
    }
    return stats, changes


@transaction.atomic
def record_group_bale_consent(group, *, phones, evidence, confirmed, actor, preview_hash=None):
    if not confirmed:
        return _plan(group, phones, evidence)[0]

    group = MessagingContactGroup.objects.select_for_update().filter(pk=group.pk, is_active=True).first()
    if not group:
        raise ConsentPreviewChanged()
    stats, changes = _plan(group, phones, evidence, lock=True)
    if stats["preview_hash"] != preview_hash:
        raise ConsentPreviewChanged()

    new_customers = [
        Customer(phone=phone, name=name or phone, created_by=actor)
        for phone, name, customer in changes if customer is None
    ]
    if new_customers:
        # A consent import should not generate sales automation for every new row.
        Customer.objects.bulk_create(new_customers, ignore_conflicts=True)
    new_matches = customers_by_normalized_phone([row.phone for row in new_customers], lock=True)
    now = timezone.now()
    defaults = {
        "consent": CrmContactChannel.CONSENT_GRANTED,
        "source": f"bale-group: {evidence}",
        "consented_at": now,
        "updated_by": actor,
    }
    recorded = 0
    for phone, _name, customer in changes:
        if customer is None:
            rows = new_matches.get(phone, [])
            if len(rows) != 1 or not rows[0].is_active:
                continue
            customer = rows[0]
        channel, created = CrmContactChannel.objects.get_or_create(
            customer=customer, channel=CrmContactChannel.CHANNEL_BALE, defaults=defaults,
        )
        if created:
            recorded += 1
        else:
            recorded += CrmContactChannel.objects.filter(
                pk=channel.pk, consent=CrmContactChannel.CONSENT_UNKNOWN,
            ).update(**defaults, updated_at=now)
    return {**stats, "recorded_count": recorded}
