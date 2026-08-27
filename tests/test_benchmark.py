from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from medmask.benchmark import corrupt_mask, corruption_plan, split_pairs, stakeholder_failure_family
from medmask.config import CORRUPTION_TYPES, BenchmarkConfig


class BenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = BenchmarkConfig(seed=42)
        yy, xx = np.ogrid[:96, :96]
        self.mask = (yy - 48) ** 2 / 25**2 + (xx - 46) ** 2 / 19**2 <= 1

    def test_split_is_seeded_and_disjoint(self) -> None:
        pairs = [(Path(f"image-{i}.jpg"), Path(f"mask-{i}.jpg")) for i in range(1000)]
        first = split_pairs(pairs, self.config)
        second = split_pairs(pairs, self.config)
        self.assertEqual(first, second)
        ids = [{image.name for image, _ in values} for values in first.values()]
        self.assertFalse(ids[0] & ids[1])
        self.assertFalse(ids[0] & ids[2])
        self.assertFalse(ids[1] & ids[2])
        self.assertEqual([len(first[key]) for key in ("train", "calibration", "test")], [650, 175, 175])

    def test_corruption_rate_and_categories_are_exact(self) -> None:
        ids = [f"case-{i}" for i in range(175)]
        plan = corruption_plan(ids, self.config)
        bad = [kind for kind in plan.values() if kind != "none"]
        self.assertEqual(len(bad), round(175 * self.config.bad_fraction))
        self.assertTrue(set(CORRUPTION_TYPES).issubset(set(bad)))

    def test_every_corruption_is_deterministic_and_changes_mask(self) -> None:
        for kind in CORRUPTION_TYPES:
            with self.subTest(kind=kind):
                first = corrupt_mask(self.mask, kind, 99)
                second = corrupt_mask(self.mask, kind, 99)
                np.testing.assert_array_equal(first, second)
                self.assertFalse(np.array_equal(first, self.mask))

    def test_technical_probes_map_to_stakeholder_failure_families(self) -> None:
        for kind in ("missing_mask", "under_segmentation", "missing_component"):
            self.assertEqual(stakeholder_failure_family(kind), "pathology_coverage_failure")
        for kind in ("over_segmentation", "shifted_mask", "false_additional_region", "damaged_boundary"):
            self.assertEqual(stakeholder_failure_family(kind), "incorrect_boundary")
        self.assertEqual(stakeholder_failure_family("none"), "no_injected_failure")


if __name__ == "__main__":
    unittest.main()
