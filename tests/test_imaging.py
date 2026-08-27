from __future__ import annotations

import unittest

import numpy as np

from medmask.imaging import connected_components, dice, geometry, iou, shift_mask


class ImagingTests(unittest.TestCase):
    def test_overlap_metrics(self) -> None:
        mask = np.zeros((10, 10), dtype=bool)
        mask[2:6, 2:6] = True
        shifted = shift_mask(mask, 1, 0)
        self.assertEqual(dice(mask, mask), 1.0)
        self.assertEqual(iou(mask, mask), 1.0)
        self.assertLess(dice(mask, shifted), 1.0)

    def test_components_and_geometry(self) -> None:
        mask = np.zeros((10, 10), dtype=bool)
        mask[1:3, 1:3] = True
        mask[7:9, 7:9] = True
        count, _ = connected_components(mask)
        self.assertEqual(count, 2)
        self.assertEqual(geometry(mask)["component_count"], 2.0)


if __name__ == "__main__":
    unittest.main()
