"""Safely import phone-only leads exported from the SMS panel."""

import hashlib
import json
import math
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.utils import timezone
from openpyxl import load_workbook

from customers.models import Customer
from customers.services import normalize_phone


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
SOURCE_NOTE = "ورود از پنل پیامکی"


def _cell_phone(value):
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or int(value) != value:
            return ""
        raw = str(int(value))
    else:
        raw = str(value).strip().translate(PERSIAN_DIGITS)
    normalized = normalize_phone(raw)
    if len(normalized) == 11 and normalized.startswith("09") and normalized.isdigit():
        return normalized
    return ""


def _date_label(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None or not str(value).strip():
        return ""
    return str(value).strip()[:80]


def _file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_rows(path):
    try:
        workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    except Exception as exc:
        raise CommandError("فایل اکسل قابل خواندن نیست یا ساختار معتبر XLSX ندارد.") from exc

    try:
        if len(workbook.sheetnames) != 1:
            raise CommandError("فایل باید دقیقاً یک برگه داشته باشد.")
        sheet = workbook[workbook.sheetnames[0]]
        rows = sheet.iter_rows(values_only=True)
        try:
            headers = next(rows)
        except StopIteration:
            raise CommandError("برگهٔ اکسل خالی است.")

        header_map = {}
        for index, header in enumerate(headers):
            if header is not None:
                header_map[str(header).strip().casefold()] = index
        if "number" not in header_map:
            raise CommandError("ستون Number در فایل پیدا نشد.")

        phone_index = header_map["number"]
        date_index = header_map.get("adddate")
        records = []
        seen = set()
        for row_number, row in enumerate(rows, start=2):
            if not any(value is not None and str(value).strip() for value in row):
                continue
            raw_phone = row[phone_index] if phone_index < len(row) else None
            phone = _cell_phone(raw_phone)
            if not phone:
                records.append({"row": row_number, "phone": "", "status": "invalid"})
                continue
            if phone in seen:
                records.append({"row": row_number, "phone": phone, "status": "duplicate_in_file"})
                continue
            seen.add(phone)
            raw_date = row[date_index] if date_index is not None and date_index < len(row) else None
            records.append({
                "row": row_number,
                "phone": phone,
                "date": _date_label(raw_date),
                "status": "candidate",
            })
        return records
    finally:
        workbook.close()


class Command(BaseCommand):
    help = "Preview or import SMS-panel phone numbers as new CRM leads."

    def add_arguments(self, parser):
        parser.add_argument("workbook", help="Path to the SMS-panel XLSX file")
        parser.add_argument("--apply", action="store_true", help="Create leads after confirming the preview")
        parser.add_argument("--expected-sha256", help="SHA-256 printed by preview; required with --apply")
        parser.add_argument("--expected-create-count", type=int, help="Expected new-lead count from preview")
        parser.add_argument("--created-by", help="Optional CRM username to record as creator")
        parser.add_argument("--report", help="Optional path for a JSON summary (contains no full phone numbers)")

    def handle(self, *args, **options):
        path = Path(options["workbook"]).expanduser()
        if not path.is_file():
            raise CommandError("فایل اکسل در مسیر داده‌شده پیدا نشد.")
        if path.stat().st_size > 20 * 1024 * 1024:
            raise CommandError("حجم فایل از سقف ۲۰ مگابایت بیشتر است.")

        file_hash = _file_sha256(path)
        records = _read_rows(path)
        candidates = [record for record in records if record["status"] == "candidate"]
        if not records:
            raise CommandError("هیچ ردیف داده‌ای در فایل پیدا نشد.")

        candidate_phones = {record["phone"] for record in candidates}
        existing = set()
        if candidate_phones:
            # Compare normalized values so historic +98/0098/space-formatted
            # entries are skipped too, not only exact canonical DB strings.
            for stored_phone in Customer.objects.values_list("phone", flat=True).iterator():
                normalized = normalize_phone(str(stored_phone).translate(PERSIAN_DIGITS))
                if normalized in candidate_phones:
                    existing.add(normalized)
        for record in candidates:
            record["status"] = "existing" if record["phone"] in existing else "create"

        counts = Counter(record["status"] for record in records)
        planned_create = counts["create"]
        invalid_count = counts["invalid"]
        duplicate_count = counts["duplicate_in_file"]

        if options["apply"]:
            expected_hash = (options.get("expected_sha256") or "").strip().lower()
            if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                raise CommandError("برای اعمال، --expected-sha256 را با مقدار پیش‌نمایش وارد کنید.")
            if expected_hash != file_hash:
                raise CommandError("SHA-256 فایل با پیش‌نمایش یکی نیست؛ ابتدا پیش‌نمایش تازه بگیرید.")
            if options.get("expected_create_count") != planned_create:
                raise CommandError("تعداد قابل‌افزودن با پیش‌نمایش یکی نیست؛ ابتدا پیش‌نمایش تازه بگیرید.")
            if invalid_count or duplicate_count:
                raise CommandError("فایل ردیف نامعتبر یا شمارهٔ تکراری دارد؛ چیزی ثبت نشد.")

            creator = None
            if options.get("created_by"):
                try:
                    creator = get_user_model().objects.get(username=options["created_by"])
                except get_user_model().DoesNotExist as exc:
                    raise CommandError("کاربری با این نام پیدا نشد؛ مقدار --created-by را بررسی کنید.") from exc

            now = timezone.now()
            new_customers = []
            for record in records:
                if record["status"] != "create":
                    continue
                note = SOURCE_NOTE
                if record.get("date"):
                    note += "؛ تاریخ ثبت در پنل: " + record["date"]
                new_customers.append(Customer(
                    name=record["phone"],
                    phone=record["phone"],
                    note=note,
                    stage=Customer.STAGE_NEW,
                    source=Customer.SOURCE_OTHER,
                    created_by=creator,
                    created_at=now,
                    updated_at=now,
                ))

            try:
                with transaction.atomic():
                    Customer.objects.bulk_create(new_customers, batch_size=500)
            except IntegrityError as exc:
                raise CommandError(
                    "ثبت به دلیل تغییر هم‌زمان یا تعارض شماره انجام نشد؛ هیچ ردیفی از این اجرا ثبت نماند. پیش‌نمایش را دوباره اجرا کنید."
                ) from exc

            counts["created"] = len(new_customers)

        report = {
            "mode": "apply" if options["apply"] else "preview",
            "file_sha256": file_hash,
            "input_rows": len(records),
            "valid_unique_rows": len(candidates),
            "would_create": planned_create,
            "existing_skipped": counts["existing"],
            "duplicate_in_file": duplicate_count,
            "invalid": invalid_count,
        }
        if options["apply"]:
            report["created"] = counts["created"]
            report["created_by"] = options.get("created_by") or None
            report["completed_at"] = timezone.now().isoformat()
        else:
            report["row_results"] = [
                {"row": record["row"], "status": record["status"],
                 "phone_suffix": record["phone"][-4:] if record["phone"] else None}
                for record in records
            ]

        output = json.dumps(report, ensure_ascii=False, indent=2)
        if options.get("report"):
            report_path = Path(options["report"]).expanduser().resolve()
            if report_path == path.resolve():
                raise CommandError("مسیر گزارش نمی‌تواند روی فایل ورودی نوشته شود.")
            report_path.write_text(output + "\n", encoding="utf-8")
        self.stdout.write(output)
