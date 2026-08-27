from __future__ import annotations

import unittest

from medmask.business import SCENARIO_DISCLAIMER, calculate_business_impact


class BusinessImpactTests(unittest.TestCase):
    def test_frozen_benchmark_scenario_is_arithmetically_correct(self) -> None:
        result = calculate_business_impact(175, 0.52, 2.0, 90.0)
        self.assertEqual(result["inspections_avoided"], 91)
        self.assertEqual(result["mandatory_inspections"], 84)
        self.assertAlmostEqual(result["manual_review_rate"], 0.48)
        self.assertAlmostEqual(result["estimated_hours_released"], 91 * 2 / 60)
        self.assertAlmostEqual(result["estimated_review_cost_avoided"], 91 * 2 / 60 * 90)
        self.assertEqual(result["disclaimer"], SCENARIO_DISCLAIMER)

    def test_time_and_cost_remain_unknown_without_user_assumptions(self) -> None:
        result = calculate_business_impact(175, 0.52)
        self.assertIsNone(result["estimated_hours_released"])
        self.assertIsNone(result["estimated_review_cost_avoided"])


if __name__ == "__main__":
    unittest.main()
