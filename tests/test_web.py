from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WebArtifactTests(unittest.TestCase):
    def test_app_contains_required_product_surfaces(self) -> None:
        source = "\n".join(
            (ROOT / "frontend" / filename).read_text(encoding="utf-8")
            for filename in ("app.js", "business.js")
        )
        for required in (
            "Batch dashboard",
            "Review queue",
            "Case detail",
            "Audit & methodology",
            "Reviewer insights",
            "Learning backlog",
            "Top recurring failure patterns",
            "Safety & evidence",
            "Feedback enters quarantine",
            "Do not enter patient-identifying information",
            "Flag possible incorrect review",
            "Resolve adjudication",
            "Research prototype — not for clinical use",
            "Business impact",
            "Seeded pilot simulation — not production activity",
            "original medical image + final binary candidate mask",
            "Requires researcher approval",
            "Stakeholder aspiration: “10x less”",
            "Scenario estimate based on configurable assumptions",
        ):
            self.assertIn(required, source)

    def test_cached_report_is_held_out_and_asset_paths_resolve(self) -> None:
        report_path = ROOT / "frontend" / "runtime" / "demo.json"
        if not report_path.exists():
            self.skipTest("Generated runtime cache is intentionally not committed")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["benchmark"]["split_sizes"]["test"], report["metrics"]["total_cases"])
        self.assertTrue(report["cases"])
        for case in report["cases"]:
            for asset in case["assets"].values():
                self.assertTrue((ROOT / "frontend" / asset.removeprefix("/")).is_file())
            ran_model = any(item["tool"] == "Independent Segmentation" for item in case["tool_trace"])
            self.assertEqual(case["runtime"]["model_calls"], int(ran_model))
            if case["corruption_type"] == "missing_mask":
                self.assertFalse(ran_model)
        self.assertTrue(report["correction_release_assessment"]["passed"])
        self.assertTrue(report["correction_release_assessment"]["shipped_correction_enabled"])
        self.assertEqual(report["benchmark"]["config"]["seed"], 20260901)
        self.assertEqual(report["metrics"]["proposed_corrections"], 5)
        self.assertEqual(report["metrics"]["bad_mask_recall"], 1.0)
        self.assertEqual(report["metrics"]["workload_reduction"], 0.52)
        self.assertEqual(report["metrics"]["alert_precision"], 0.3095)
        self.assertTrue(report["qa_release_assessment"]["passed"])
        self.assertEqual(report["qa_release_assessment"]["status"], "release_candidate")
        families = {(case["stakeholder_failure_family"], case["decision"]) for case in report["cases"]}
        self.assertIn(("pathology_coverage_failure", "HUMAN_REVIEW"), families)
        self.assertIn(("incorrect_boundary", "PROPOSE_CORRECTION"), families)
        self.assertTrue(any(case["decision"] == "AUTO_ACCEPT" and not case["is_bad"] for case in report["cases"]))
        for case in report["cases"]:
            self.assertEqual(case["integration_contract"]["upstream_inputs"], ["original_image", "final_binary_candidate_mask"])
            self.assertFalse(case["integration_contract"]["upstream_model_internals_required"])
            self.assertFalse(case["integration_contract"]["reference_available_at_inference"])
            self.assertFalse(case["review_contract"]["candidate_overwrite_permitted"])

    def test_learning_and_safety_routes_are_explicit(self) -> None:
        source = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn("recorded_in_browser", source)
        self.assertIn("seeded_demo", source)
        self.assertIn("blocked_until_release_gates_pass", source)
        self.assertIn("active release unchanged", source.lower())
        for status in ("New", "Awaiting adjudication", "Verified", "Rejected", "Used in evaluation"):
            self.assertIn(status, source)



if __name__ == "__main__":
    unittest.main()
