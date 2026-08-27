from __future__ import annotations

import inspect
import unittest
from unittest.mock import patch

import numpy as np

from medmask.qa import CorrectionPolicy, FEATURE_NAMES, RiskPolicy, analyze_case, build_correction, fit_policy
from medmask.evaluate import _risk_coverage


class QaTests(unittest.TestCase):
    def test_reference_mask_cannot_cross_inference_boundary(self) -> None:
        parameters = inspect.signature(analyze_case).parameters
        self.assertNotIn("reference", parameters)
        self.assertNotIn("ground_truth", parameters)

    def test_empty_candidate_short_circuits_expensive_tools(self) -> None:
        image = np.zeros((20, 20, 3), dtype=np.uint8)
        candidate = np.zeros((20, 20), dtype=bool)
        policy = RiskPolicy(np.zeros(len(FEATURE_NAMES)), np.ones(len(FEATURE_NAMES)), np.zeros(len(FEATURE_NAMES)), 0, 0.5, 0.95)
        result = analyze_case("empty", image, candidate, None, 0.0, policy)
        self.assertEqual(result["decision"], "HUMAN_REVIEW")
        self.assertIn("pathology coverage failure", result["explanation"].lower())
        self.assertTrue(result["review_contract"]["researcher_action_required"])
        self.assertFalse(result["review_contract"]["candidate_overwrite_permitted"])
        self.assertEqual(result["runtime"]["model_calls"], 0)
        tools = [item["tool"] for item in result["tool_trace"]]
        self.assertNotIn("Independent Segmentation", tools)
        self.assertNotIn("Disagreement Analyzer", tools)

    def test_calibration_threshold_meets_target_recall(self) -> None:
        rng = np.random.default_rng(1)
        good = rng.normal(0.0, 0.3, size=(60, len(FEATURE_NAMES)))
        bad = rng.normal(2.0, 0.3, size=(15, len(FEATURE_NAMES)))
        rows = np.vstack([good, bad])
        labels = np.asarray([0] * len(good) + [1] * len(bad))
        policy = fit_policy(rows, labels, 0.95)
        risks = np.asarray([policy.risk(row) for row in bad])
        self.assertGreaterEqual(float((risks >= policy.threshold).mean()), 0.95)

    def test_hard_safety_guard_blocks_auto_accept(self) -> None:
        image = np.full((24, 24, 3), 120, dtype=np.uint8)
        candidate = np.zeros((24, 24), dtype=bool)
        candidate[6:18, 6:18] = True
        policy = RiskPolicy(
            means=np.zeros(len(FEATURE_NAMES)),
            scales=np.ones(len(FEATURE_NAMES)),
            coefficients=np.zeros(len(FEATURE_NAMES)),
            intercept=0,
            threshold=0.99,
            target_bad_recall=1.0,
            safety_guards={
                "rough_boundary": 0.0,
                "missing_candidate_smaller_fraction": 2.0,
                "missing_disagreement": 2.0,
                "missing_boundary_disagreement": 2.0,
            },
        )
        result = analyze_case("guarded", image, candidate, candidate.copy(), 0.9, policy)
        self.assertEqual(result["decision"], "HUMAN_REVIEW")
        self.assertIn("safety guard", result["explanation"])
        self.assertEqual(result["runtime"]["model_calls"], 1)

    def test_risk_coverage_keeps_guarded_cases_alerted(self) -> None:
        cases = [
            {"risk_score": 0.05, "is_bad": True, "safety_guard_reasons": ["rough boundary"]},
            {"risk_score": 0.05, "is_bad": False, "safety_guard_reasons": []},
        ]
        highest_threshold = _risk_coverage(cases)[-1]
        self.assertEqual(highest_threshold["bad_mask_recall"], 1.0)
        self.assertEqual(highest_threshold["auto_accept_coverage"], 0.5)

    def test_guard_risk_floor_suppresses_low_risk_false_alarm(self) -> None:
        features = np.zeros(len(FEATURE_NAMES))
        features[FEATURE_NAMES.index("low_compactness")] = 1.0
        policy = RiskPolicy(
            means=np.zeros(len(FEATURE_NAMES)), scales=np.ones(len(FEATURE_NAMES)),
            coefficients=np.zeros(len(FEATURE_NAMES)), intercept=-6.0, threshold=0.9,
            target_bad_recall=1.0,
            safety_guards={
                "rough_boundary": 0.5,
                "missing_candidate_smaller_fraction": 2.0,
                "missing_disagreement": 2.0,
                "missing_boundary_disagreement": 2.0,
                "guard_risk_floor_fraction": 0.3,
            },
        )
        risk = policy.risk(features)
        self.assertLess(risk, policy.threshold * 0.3)
        self.assertEqual(policy.guard_reasons(features, risk), [])

    def test_strong_guard_bypasses_risk_floor(self) -> None:
        features = np.zeros(len(FEATURE_NAMES))
        features[FEATURE_NAMES.index("disagreement")] = 0.95
        features[FEATURE_NAMES.index("boundary_disagreement")] = 0.85
        policy = RiskPolicy(
            means=np.zeros(len(FEATURE_NAMES)), scales=np.ones(len(FEATURE_NAMES)),
            coefficients=np.zeros(len(FEATURE_NAMES)), intercept=-6.0, threshold=0.9,
            target_bad_recall=1.0,
            safety_guards={
                "rough_boundary": 2.0,
                "missing_candidate_smaller_fraction": 2.0,
                "missing_disagreement": 2.0,
                "missing_boundary_disagreement": 2.0,
                "guard_risk_floor_fraction": 0.3,
                "strong_disagreement": 0.9,
                "strong_boundary_disagreement": 0.8,
            },
        )
        risk = policy.risk(features)
        self.assertLess(risk, policy.threshold * 0.3)
        self.assertEqual(policy.guard_reasons(features, risk), ["strong mask disagreement"])

    def test_conservative_correction_trims_only_outside_consensus(self) -> None:
        candidate = np.zeros((32, 32), dtype=bool)
        independent = np.zeros_like(candidate)
        candidate[4:28, 4:28] = True
        independent[10:22, 10:22] = True
        correction, strategy = build_correction(candidate, independent)
        self.assertEqual(strategy, "consensus_trim_r4")
        self.assertTrue(np.all(correction <= candidate))
        self.assertLess(int(correction.sum()), int(candidate.sum()))

    def test_explicit_correction_rule_is_inspectable_and_deterministic(self) -> None:
        policy = CorrectionPolicy(
            means=np.zeros(len(FEATURE_NAMES)),
            scales=np.ones(len(FEATURE_NAMES)),
            coefficients=np.zeros(len(FEATURE_NAMES)),
            intercept=0,
            threshold=0.5,
            minimum_gain=0.05,
            minimum_result_dice=0.55,
            calibration_precision=1.0,
            calibration_proposals=2,
            enabled=True,
            rules=[{"conditions": [
                {"feature": "candidate_area_ratio", "operator": ">=", "threshold": 0.1},
                {"feature": "low_region_color_contrast", "operator": ">=", "threshold": 0.7},
            ]}],
        )
        features = np.zeros(len(FEATURE_NAMES))
        features[FEATURE_NAMES.index("candidate_area_ratio")] = 0.2
        features[FEATURE_NAMES.index("low_region_color_contrast")] = 0.8
        features[FEATURE_NAMES.index("low_image_edge_alignment")] = 0.5
        features[FEATURE_NAMES.index("independent_low_edge_alignment")] = 0.2
        self.assertEqual(policy.benefit_probability(features), 1.0)
        features[FEATURE_NAMES.index("candidate_area_ratio")] = 0.05
        self.assertEqual(policy.benefit_probability(features), 0.0)

    def test_proposed_correction_requires_researcher_approval(self) -> None:
        image = np.full((24, 24, 3), 120, dtype=np.uint8)
        candidate = np.zeros((24, 24), dtype=bool)
        independent = np.zeros_like(candidate)
        candidate[5:18, 5:18] = True
        independent[7:20, 7:20] = True
        policy = RiskPolicy(
            means=np.zeros(len(FEATURE_NAMES)), scales=np.ones(len(FEATURE_NAMES)),
            coefficients=np.zeros(len(FEATURE_NAMES)), intercept=8.0, threshold=0.5,
            target_bad_recall=1.0,
        )
        correction_policy = CorrectionPolicy(
            means=np.zeros(len(FEATURE_NAMES)), scales=np.ones(len(FEATURE_NAMES)),
            coefficients=np.zeros(len(FEATURE_NAMES)), intercept=8.0, threshold=0.5,
            minimum_gain=0.05, minimum_result_dice=0.55, calibration_precision=1.0,
            calibration_proposals=2, enabled=True,
        )
        with patch.object(CorrectionPolicy, "benefit_probability", return_value=1.0):
            result = analyze_case("correction", image, candidate, independent, 0.9, policy, correction_policy)
        self.assertEqual(result["decision"], "PROPOSE_CORRECTION")
        self.assertTrue(result["review_contract"]["researcher_final_mask_owner"])
        self.assertTrue(result["review_contract"]["researcher_action_required"])
        self.assertFalse(result["review_contract"]["candidate_overwrite_permitted"])
        self.assertIn("requires researcher approval", result["explanation"].lower())


if __name__ == "__main__":
    unittest.main()
