"""Deterministic inventory math regressions using synthetic data only."""
import unittest
from datetime import date

from app.services.inventory_math import (
    DEFAULTS, average_daily_demand, classify_stock, days_of_stock,
    derive_demand_from_store_pattern, overstock_analysis, recommended_quantity,
    reorder_point, safety_stock, settings_with_defaults, stockout_risk,
)


class InventoryMathTests(unittest.TestCase):
    def test_zero_sale_days_are_included(self):
        result = average_daily_demand([10, 0, 5])
        self.assertEqual(result.avg_daily_demand, 5)
        self.assertEqual(result.days_observed, 3)
        self.assertEqual(result.basis, "sku_history")

    def test_empty_history(self):
        self.assertEqual(average_daily_demand([]).basis, "no_data")

    def test_explicit_invalid_period(self):
        for period in (0, -1):
            with self.subTest(period=period):
                self.assertEqual(
                    average_daily_demand([10], period_days=period).basis,
                    "no_data",
                )

    def test_explicit_observation_period(self):
        self.assertEqual(average_daily_demand([20], period_days=4).avg_daily_demand, 5)

    def test_estimate_is_labeled(self):
        result = derive_demand_from_store_pattern(40, 4, [10, 20, 10, 20])
        self.assertEqual(result.avg_daily_demand, 10)
        self.assertEqual(result.basis, "store_pattern_derived")

    def test_days_of_stock(self):
        self.assertEqual(days_of_stock(25, 10), 2.5)
        self.assertIsNone(days_of_stock(25, 0))
        self.assertEqual(days_of_stock(0, 10), 0)

    def test_safety_stock_methods(self):
        self.assertEqual(safety_stock(10, 7, DEFAULTS)[0], 50)
        self.assertEqual(safety_stock(10, 7, {**DEFAULTS, "safety_method": "percentage"})[0], 14)
        self.assertEqual(safety_stock(10, 4, {**DEFAULTS, "safety_method": "variability"},
                                      demand_variability=2)[0], 6.6)

    def test_reorder_point(self):
        self.assertEqual(reorder_point(10, 7, 50), 120)

    def test_replenishment_accounts_for_incoming_stock(self):
        self.assertEqual(recommended_quantity(forecast_demand=100, safety=20,
                         available_stock=30, on_order=10, on_route=5), 75)
        self.assertEqual(recommended_quantity(forecast_demand=10, safety=5,
                         available_stock=20), 0)

    def test_stock_classification(self):
        for stock, expected in [(0, "out_of_stock"), (20, "critical"),
                                (60, "low"), (200, "healthy"), (700, "overstock")]:
            with self.subTest(stock=stock):
                self.assertEqual(classify_stock(available_stock=stock,
                    avg_daily_demand=10, reorder_pt=100, cfg=DEFAULTS), expected)

    def test_stockout_without_supply(self):
        result = stockout_risk(available_stock=0, avg_daily_demand=10,
                               lead_time_days=7, safety=50, today=date(2026, 1, 1))
        self.assertEqual(result.level, "critical")
        self.assertEqual(result.score, 100)
        self.assertEqual(result.expected_stockout_date, "2026-01-01")

    def test_overstock_value(self):
        result = overstock_analysis(available_stock=700, avg_daily_demand=10,
                                    unit_value=2, cfg=DEFAULTS)
        self.assertTrue(result.is_overstock)
        self.assertEqual(result.excess_units, 100)
        self.assertEqual(result.excess_value, 200)

    def test_settings_override_does_not_mutate_defaults(self):
        cfg = settings_with_defaults([{"key": "safety_days", "value": "8"}])
        self.assertEqual(cfg["safety_days"], 8)
        self.assertEqual(DEFAULTS["safety_days"], 5)


if __name__ == "__main__":
    unittest.main()
