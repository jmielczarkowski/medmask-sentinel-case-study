from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SafetyCaseTests(unittest.TestCase):
    def test_all_ten_hazards_have_traceable_records(self) -> None:
        safety = (ROOT / "docs" / "SAFETY_CASE.md").read_text(encoding="utf-8")
        for number in range(1, 11):
            self.assertIn(f"### H{number:02d}", safety)
        for field in ("Cause / potential harm", "Initial risk", "Controls", "Evidence", "Residual risk", "Status / owner"):
            self.assertIn(field, safety)

    def test_primary_context_sources_and_public_design_boundary_are_recorded(self) -> None:
        safety = (ROOT / "docs" / "SAFETY_CASE.md").read_text(encoding="utf-8")
        design = (ROOT / "docs" / "DESIGN_CONTEXT.md").read_text(encoding="utf-8")
        self.assertIn("health.ec.europa.eu", safety)
        self.assertIn("digital-strategy.ec.europa.eu", safety)
        self.assertIn("commission.europa.eu", safety)
        self.assertIn("no third-party logo", design)
        self.assertIn("not affiliated with or endorsed", design)


if __name__ == "__main__":
    unittest.main()
