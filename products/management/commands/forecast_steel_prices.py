import csv
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, F, Max, Min
from django.db.models.functions import TruncDate

from products.market import TEHRAN_TZ, tehran_localdate
from products.models import PricingBasis, ProductPriceSnapshot
from products.price_forecasting import Price, forecast_series


def _csv_prices(path, start, as_of):
    """فایل تک‌محصولی را با تاریخ و زمان انتشار در همان روز تهران می‌خواند."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"date", "observed_at", "price_toman_per_kg"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("CSV requires date, observed_at, and price_toman_per_kg.")
        prices = []
        for row in reader:
            day = date.fromisoformat(row["date"])
            if not start <= day <= as_of:
                continue
            observed_at = datetime.fromisoformat(row["observed_at"])
            if observed_at.utcoffset() is None or observed_at.astimezone(TEHRAN_TZ).date() != day:
                raise ValueError(f"CSV line {reader.line_num} has a missing time zone or mismatched date.")
            prices.append(Price(day, float(row["price_toman_per_kg"])))
    return prices


class Command(BaseCommand):
    help = "Audit steel catalog history or evaluate offline forecasts for a single product and pricing basis."

    def add_arguments(self, parser):
        parser.add_argument("--product", type=int, help="Product ID. Omit to audit coverage.")
        parser.add_argument("--basis", choices=PricingBasis.values, default=PricingBasis.KG)
        parser.add_argument("--as-of", type=date.fromisoformat, help="Last completed Tehran-local day.")
        parser.add_argument("--test-from", type=date.fromisoformat, help="First possible forecast origin of the final test.")
        parser.add_argument("--lookback", type=int, default=730, help="Maximum calendar days of snapshots.")
        parser.add_argument("--input-csv", type=Path, help="Optional offline file for exactly one product and basis.")

    def handle(self, *args, **options):
        today = tehran_localdate()
        as_of = options["as_of"] or (today - timedelta(days=1))
        lookback = options["lookback"]
        product = options["product"]
        basis = options["basis"]
        file = options["input_csv"]
        if as_of >= today:
            raise CommandError("--as-of must be a completed Tehran-local day.")
        if not 30 <= lookback <= 1825:
            raise CommandError("--lookback must be between 30 and 1825 calendar days.")
        if product is not None and product < 1:
            raise CommandError("--product must be a positive product ID.")
        if product is None and (file or options["test_from"]):
            raise CommandError("--input-csv and --test-from require --product.")

        start = as_of - timedelta(days=lookback - 1)
        if file:
            try:
                prices = _csv_prices(file, start, as_of)
            except (OSError, ValueError, TypeError, csv.Error) as error:
                raise CommandError(str(error)) from error
            source = "input_csv"
        else:
            end = datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=TEHRAN_TZ)
            snapshots = ProductPriceSnapshot.objects.filter(
                source="catalog",
                pricing_basis=basis,
                normalized_price_kg__gt=0,
                observed_on__range=(start, as_of),
                observed_at__lt=end,
            ).alias(recorded_day=TruncDate("observed_at", tzinfo=TEHRAN_TZ)).filter(recorded_day=F("observed_on"))
            if product is None:
                self._audit(snapshots.filter(product__is_active=True), start, as_of, basis)
                return
            prices = [
                Price(day, float(value))
                for day, value in snapshots.filter(product_id=product)
                .order_by("observed_on").values_list("observed_on", "normalized_price_kg").iterator()
            ]
            source = "product_price_snapshot"

        try:
            report = forecast_series(prices, as_of, options["test_from"])
        except ValueError as error:
            raise CommandError(str(error)) from error
        report.update({"product_id": product, "pricing_basis": basis, "source": source, "unit": "toman_per_kg"})
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))

    def _audit(self, snapshots, start, as_of, basis):
        """پوشش اولیهٔ ثبت‌ها را می‌شمارد. آمادگی نهایی به جفت‌های زمانی معتبر بستگی دارد."""
        series = snapshots.order_by().values("product_id").annotate(
            observations=Count("pk"), first=Min("observed_on"), latest=Max("observed_on"),
        )
        result = {
            "mode": "snapshot_inventory",
            "pricing_basis": basis,
            "first_day": start.isoformat(),
            "as_of_tehran": as_of.isoformat(),
            "series_with_observations": series.count(),
            "top_series": list(series.order_by("-observations", "product_id")[:20]),
        }
        self.stdout.write(json.dumps(result, default=date.isoformat, indent=2))
