import re

from django.utils import timezone
from rest_framework import serializers

from .contact_cards import destination_exists, mobile_number
from .models import CrmContactChannel


_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


# اعداد فارسی و عربی و پیش‌شمارهٔ بین‌المللی را به قالب داخلی تبدیل می‌کند. خروجی شمارهٔ ثابت یا موبایل است و برای مقدار نامعتبر رشتهٔ خالی است.
def _phone(value):
    cleaned = value.translate(_DIGITS)
    if not re.fullmatch(r"\+?[0-9 ()-]+", cleaned):
        return ""
    digits = re.sub(r"[^0-9]", "", cleaned)
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    return digits if re.fullmatch(r"0[1-9][0-9]{9}", digits) else ""


# شماره‌های قدیمی را چه رشته باشند چه دیکشنری، با کلید شماره نگه می‌دارد تا هنگام ویرایش برچسب و اطلاعات قبلی هر خط حفظ شود.
def _previous_entries(customer):
    result = {}
    entries = customer.extra_phones if isinstance(customer.extra_phones, list) else []
    for row in entries:
        data = row if isinstance(row, dict) else {"phone": row}
        number = str(data.get("phone") or data.get("number") or data.get("value") or "").strip()
        if number:
            result[_phone(number) or number] = data
    return result


# ساختار ورودی هر خط اضافه را مشخص می‌کند. شماره لازم است و نام رابط اختیاری است.
class ContactPhoneLineSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)
    contact_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")


# ورودی ویرایش پرونده را می‌گیرد و موبایل اصلی و حداکثر ۵۰ خط اضافه را با هم ذخیره می‌کند.
class CustomerPhonesSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)
    extra_phones = ContactPhoneLineSerializer(many=True, max_length=50)

    # شماره‌ها را یکدست می‌کند و تکرار در همان پرونده را می‌گیرد. مقدار قدیمیِ نامعتبر فقط در صورت حفظ شدن پذیرفته می‌شود.
    def validate(self, attrs):
        customer = self.instance
        primary = _phone(attrs["phone"])
        if not primary.startswith("09"):
            if attrs["phone"] != customer.phone:
                raise serializers.ValidationError({"phone": "موبایل اصلی معتبر وارد کنید."})
            primary = customer.phone
        previous = _previous_entries(customer)
        used = {_phone(primary) or primary}
        lines = []
        for index, row in enumerate(attrs["extra_phones"], 1):
            number = _phone(row["phone"]) or row["phone"]
            original = previous.get(number, {})
            if not _phone(number) and number not in previous:
                raise serializers.ValidationError({"extra_phones": f"شمارهٔ خط {index} معتبر نیست."})
            if number in used:
                raise serializers.ValidationError({"extra_phones": f"شمارهٔ خط {index} تکراری است."})
            used.add(number)
            contact_name = row["contact_name"]
            old_label = original.get("label") if original.get("label") != original.get("contact_name") else ""
            lines.append({**original, "phone": number, "contact_name": contact_name, "label": contact_name or old_label or "خط دیگر"})
        # موبایل‌های تازه را با پرونده‌های دیگر تطبیق می‌دهد تا ویرایش نام رابط به‌خاطر شمارهٔ قبلی متوقف نشود.
        old_mobiles = {mobile_number(customer.phone), *(mobile_number(number) for number in previous)}
        new_mobiles = {mobile_number(number) for number in used} - old_mobiles - {""}
        if destination_exists(new_mobiles, customer.pk):
            raise serializers.ValidationError({"extra_phones": "یکی از موبایل‌های تازه در پروندهٔ دیگری ثبت شده است."})
        return {"phone": primary, "extra_phones": lines}

    # شماره‌ها را ذخیره می‌کند. اگر خود موبایل اصلی عوض شده باشد، رضایت قبلیِ تأییدشده برای مقصد تازه دوباره باید بررسی شود.
    def update(self, customer, validated_data):
        primary_changed = mobile_number(customer.phone) != mobile_number(validated_data["phone"])
        customer.phone = validated_data["phone"]
        customer.extra_phones = validated_data["extra_phones"]
        customer.save(update_fields=["phone", "extra_phones", "updated_at"])
        if primary_changed:
            customer.contact_channels.filter(consent=CrmContactChannel.CONSENT_GRANTED).update(
                consent=CrmContactChannel.CONSENT_UNKNOWN,
                consented_at=None,
                source=CrmContactChannel.SOURCE_PRIMARY_PHONE_CHANGED,
                updated_at=timezone.now(),
                updated_by=self.context["request"].user,
            )
        return customer
