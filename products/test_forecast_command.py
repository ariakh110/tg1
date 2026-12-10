import json
from datetime import datetime, time, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from products.market import TEHRAN_TZ, tehran_localdate
from products.models import PricingBasis, Product, ProductPriceSnapshot


class ForecastCommandTests(TestCase):
    def test_inventory_and_training_read_only_use_same_tehran_day_and_basis(self):
        product = Product.objects.create(name="Forecast rebar")
        today = tehran_localdate()
        as_of = today - timedelta(days=1)
        for day, recorded_day, basis, source in (
            (as_of, as_of, PricingBasis.KG, "catalog"),
            (as_of, as_of, PricingBasis.TON, "catalog"),
            (as_of - timedelta(days=1), as_of, PricingBasis.KG, "catalog"),
            (as_of - timedelta(days=2), as_of - timedelta(days=2), PricingBasis.KG, "other"),
            (today, today, PricingBasis.KG, "catalog"),
        ):
            ProductPriceSnapshot.objects.create(
                product=product,
                pricing_basis=basis,
                price=100_000,
                normalized_price_kg=100_000,
                observed_on=day,
                observed_at=datetime.combine(recorded_day, time(0, 5), tzinfo=TEHRAN_TZ),
                source=source,
            )
        inventory = StringIO()
        call_command("forecast_steel_prices", stdout=inventory)
        self.assertEqual(json.loads(inventory.getvalue())["top_series"][0]["observations"], 1)
        result = StringIO()
        call_command("forecast_steel_prices", product=product.pk, stdout=result)
        report = json.loads(result.getvalue())
        self.assertEqual(report["observations"], 1)
        self.assertEqual(report["latest_observation"], as_of.isoformat())
        self.assertEqual(report["horizons"][0]["status"], "insufficient_history")
        self.assertEqual(ProductPriceSnapshot.objects.count(), 5)
