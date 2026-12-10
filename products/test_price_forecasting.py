from datetime import date, timedelta
from math import exp
from unittest import TestCase

from products.price_forecasting import Price, expanding_folds, forecast_series, make_examples, split_examples


class PriceForecastingTests(TestCase):
    def setUp(self):
        first = date(2026, 1, 1)
        self.prices = [Price(first + timedelta(days=i), 100_000 * exp(i * 0.003)) for i in range(150)]
        self.as_of = self.prices[-1].day
        self.cutoff = self.prices[105].day

    def test_calendar_horizon_and_split_purge_overlap(self):
        absent = self.prices[20]
        rows = [row for row in self.prices if row != absent]
        examples = make_examples(rows, 7)
        self.assertNotIn(absent.day - timedelta(days=7), {example.origin.day for example in examples})
        train, test = split_examples(examples, self.cutoff)
        self.assertLess(train[-1].target.day, self.cutoff)
        self.assertGreaterEqual(test[0].origin.day, self.cutoff)
        for earlier, validation in expanding_folds(train, 7):
            self.assertLess(earlier[-1].target.day, validation[0].origin.day)
        self.assertEqual(len(examples) - len(train) - len(test), 7)

    def test_holdout_values_do_not_change_validation_or_method_choice(self):
        first = forecast_series(self.prices, self.as_of, self.cutoff)
        shocks = [
            Price(item.day, item.value * (1.3 if i % 2 else 0.7)) if item.day >= self.cutoff else item
            for i, item in enumerate(self.prices)
        ]
        changed = forecast_series(shocks, self.as_of, self.cutoff)
        self.assertNotEqual(first["dataset_sha256"], changed["dataset_sha256"])
        for original, altered in zip(first["horizons"], changed["horizons"], strict=True):
            self.assertEqual(original["validation_metrics"], altered["validation_metrics"])
            self.assertEqual(original["selected_method"], altered["selected_method"])
            self.assertNotEqual(original["test_metrics"], altered["test_metrics"])

    def test_synthetic_growth_can_beat_baseline_with_both_horizons(self):
        report = forecast_series(self.prices, self.as_of, self.cutoff)
        self.assertEqual(report, forecast_series(self.prices, self.as_of, self.cutoff))
        for horizon in report["horizons"]:
            self.assertTrue(horizon["accepted_candidate"])
            self.assertLess(horizon["test_metrics"]["selected"]["mae"], horizon["test_metrics"]["naive"]["mae"])
            forecast = horizon["forecast"]
            self.assertLessEqual(forecast["lower"], forecast["price_toman_per_kg"])
            self.assertLessEqual(forecast["price_toman_per_kg"], forecast["upper"])

    def test_empty_stale_and_flat_series_do_not_claim_a_learned_forecast(self):
        sparse = forecast_series(self.prices[:19], self.as_of)
        self.assertTrue(all(row["status"] == "insufficient_history" and row["forecast"] is None for row in sparse["horizons"]))
        flat = [Price(item.day, 100_000) for item in self.prices]
        report = forecast_series(flat, self.as_of, self.cutoff)
        self.assertTrue(all(row["status"] == "baseline" for row in report["horizons"]))
        stale = forecast_series(flat, self.as_of + timedelta(days=1), self.cutoff)
        self.assertTrue(all(row["status"] == "stale_history" and row["forecast"] is None for row in stale["horizons"]))

    def test_rejects_duplicate_days_and_ignores_future_rows(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            forecast_series(self.prices + [self.prices[-1]], self.as_of)
        with_future = self.prices + [Price(self.as_of + timedelta(days=1), 1.0)]
        self.assertEqual(forecast_series(self.prices, self.as_of), forecast_series(with_future, self.as_of))
