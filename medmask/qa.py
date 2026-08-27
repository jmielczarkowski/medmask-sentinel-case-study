from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from .imaging import boundary, boundary_f1, centroid, dice, dilate, geometry, iou


FEATURE_NAMES = (
    "empty",
    "area_extreme",
    "fragmentation",
    "border_contact",
    "low_compactness",
    "disagreement",
    "boundary_disagreement",
    "centroid_shift",
    "area_difference",
    "independent_uncertainty",
    "low_image_edge_alignment",
    "low_region_color_contrast",
    "candidate_area_ratio",
    "candidate_components",
    "candidate_smaller_fraction",
    "independent_area_ratio",
    "independent_low_compactness",
    "independent_components",
    "independent_border_contact",
    "independent_low_edge_alignment",
)


@dataclass
class RiskPolicy:
    means: np.ndarray
    scales: np.ndarray
    coefficients: np.ndarray
    intercept: float
    threshold: float
    target_bad_recall: float
    safety_guards: dict[str, float] = field(default_factory=dict)
    version: str = "calibrated-logistic-policy/1.1"

    def risk(self, features: np.ndarray) -> float:
        normalized = (features - self.means) / self.scales
        logit = float(self.intercept + normalized @ self.coefficients)
        return float(1 / (1 + np.exp(-np.clip(logit, -30, 30))))

    def guard_reasons(self, features: np.ndarray, risk: float | None = None) -> list[str]:
        if not self.safety_guards:
            return []
        low_compactness = features[FEATURE_NAMES.index("low_compactness")]
        disagreement = features[FEATURE_NAMES.index("disagreement")]
        boundary_disagreement = features[FEATURE_NAMES.index("boundary_disagreement")]
        candidate_smaller = features[FEATURE_NAMES.index("candidate_smaller_fraction")]
        area_difference = features[FEATURE_NAMES.index("area_difference")]
        fragmentation = features[FEATURE_NAMES.index("fragmentation")]
        strong_reasons: list[str] = []
        if (
            low_compactness >= self.safety_guards.get("rough_boundary", 2.0)
            and fragmentation >= self.safety_guards.get("strong_fragmentation", 2.0)
        ):
            strong_reasons.append("strong fragmented-boundary evidence")
        if (
            disagreement >= self.safety_guards.get("strong_disagreement", 2.0)
            and boundary_disagreement >= self.safety_guards.get("strong_boundary_disagreement", 2.0)
        ):
            strong_reasons.append("strong mask disagreement")
        if (
            candidate_smaller >= self.safety_guards.get("strong_missing_candidate_smaller", 2.0)
            and disagreement >= self.safety_guards.get("strong_missing_disagreement", 2.0)
            and area_difference >= self.safety_guards.get("strong_missing_area_difference", 2.0)
        ):
            strong_reasons.append("strong missing-region evidence")
        if strong_reasons:
            return strong_reasons
        risk_floor = self.safety_guards.get("guard_risk_floor_fraction", 0.0) * self.threshold
        if risk is not None and risk < risk_floor:
            return []
        reasons: list[str] = []
        if low_compactness >= self.safety_guards["rough_boundary"]:
            reasons.append("rough or damaged boundary")
        missing_component_signals = (
            candidate_smaller >= self.safety_guards["missing_candidate_smaller_fraction"]
            and disagreement >= self.safety_guards["missing_disagreement"]
            and boundary_disagreement >= self.safety_guards["missing_boundary_disagreement"]
        )
        if missing_component_signals:
            reasons.append("possible missing component")
        return reasons

    def to_dict(self) -> dict[str, object]:
        return {
            "feature_names": list(FEATURE_NAMES),
            "means": self.means.tolist(),
            "scales": self.scales.tolist(),
            "coefficients": self.coefficients.tolist(),
            "intercept": self.intercept,
            "threshold": self.threshold,
            "target_bad_recall": self.target_bad_recall,
            "safety_guards": self.safety_guards,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "RiskPolicy":
        return cls(
            means=np.asarray(value["means"], dtype=float),
            scales=np.asarray(value["scales"], dtype=float),
            coefficients=np.asarray(value["coefficients"], dtype=float),
            intercept=float(value["intercept"]),
            threshold=float(value["threshold"]),
            target_bad_recall=float(value["target_bad_recall"]),
            safety_guards={str(key): float(item) for key, item in dict(value.get("safety_guards", {})).items()},
            version=str(value["version"]),
        )


@dataclass
class CorrectionPolicy:
    means: np.ndarray
    scales: np.ndarray
    coefficients: np.ndarray
    intercept: float
    threshold: float
    minimum_gain: float
    minimum_result_dice: float
    calibration_precision: float
    calibration_proposals: int
    enabled: bool
    rules: list[dict[str, object]] = field(default_factory=list)
    version: str = "correction-benefit-gate/1.1"

    @staticmethod
    def _quality_plausible(features: np.ndarray) -> bool:
        candidate_low_edge = float(features[FEATURE_NAMES.index("low_image_edge_alignment")])
        independent_low_edge = float(features[FEATURE_NAMES.index("independent_low_edge_alignment")])
        low_region_contrast = float(features[FEATURE_NAMES.index("low_region_color_contrast")])
        return independent_low_edge <= candidate_low_edge - 0.01 and low_region_contrast >= 0.70

    def benefit_probability(self, features: np.ndarray) -> float:
        if not self._quality_plausible(features):
            return 0.0
        if self.rules:
            conditions = list(self.rules[0]["conditions"])
            matched = all(
                (
                    float(features[FEATURE_NAMES.index(str(condition["feature"]))]) >= float(condition["threshold"])
                    if condition["operator"] == ">="
                    else float(features[FEATURE_NAMES.index(str(condition["feature"]))]) <= float(condition["threshold"])
                )
                for condition in conditions
            )
            return 1.0 if matched else 0.0
        normalized = (features - self.means) / self.scales
        logit = float(self.intercept + normalized @ self.coefficients)
        return float(1 / (1 + np.exp(-np.clip(logit, -30, 30))))

    def to_dict(self) -> dict[str, object]:
        return {
            "feature_names": list(FEATURE_NAMES),
            "means": self.means.tolist(),
            "scales": self.scales.tolist(),
            "coefficients": self.coefficients.tolist(),
            "intercept": self.intercept,
            "threshold": self.threshold,
            "minimum_gain": self.minimum_gain,
            "minimum_result_dice": self.minimum_result_dice,
            "calibration_precision": self.calibration_precision,
            "calibration_proposals": self.calibration_proposals,
            "enabled": self.enabled,
            "rules": self.rules,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "CorrectionPolicy":
        return cls(
            means=np.asarray(value["means"], dtype=float),
            scales=np.asarray(value["scales"], dtype=float),
            coefficients=np.asarray(value["coefficients"], dtype=float),
            intercept=float(value["intercept"]),
            threshold=float(value["threshold"]),
            minimum_gain=float(value["minimum_gain"]),
            minimum_result_dice=float(value["minimum_result_dice"]),
            calibration_precision=float(value["calibration_precision"]),
            calibration_proposals=int(value["calibration_proposals"]),
            enabled=bool(value["enabled"]),
            rules=list(value.get("rules", [])),
            version=str(value["version"]),
        )


def inspect_features(image: np.ndarray, candidate: np.ndarray, independent: np.ndarray, independent_confidence: float) -> tuple[np.ndarray, dict[str, float]]:
    candidate_geometry = geometry(candidate)
    independent_geometry = geometry(independent)
    cy, cx = centroid(candidate)
    iy, ix = centroid(independent)
    candidate_area = candidate_geometry["area_ratio"]
    independent_area = independent_geometry["area_ratio"]
    candidate_smaller_fraction = max(0.0, (independent_area - candidate_area) / max(1e-6, independent_area))
    gray = image.astype(np.float64).mean(axis=2) / 255.0
    gy, gx = np.gradient(gray)
    gradient = np.hypot(gy, gx)
    candidate_boundary = boundary(candidate)
    edge_alignment = float(gradient[candidate_boundary].mean() / max(1e-6, gradient.mean())) if candidate_boundary.any() else 0.0
    independent_boundary = boundary(independent)
    independent_edge_alignment = float(gradient[independent_boundary].mean() / max(1e-6, gradient.mean())) if independent_boundary.any() else 0.0
    outer_ring = dilate(candidate, 3) & ~candidate
    if candidate.any() and outer_ring.any():
        inside_color = image[candidate].astype(float).mean(axis=0)
        outside_color = image[outer_ring].astype(float).mean(axis=0)
        color_contrast = float(np.linalg.norm(inside_color - outside_color) / (255 * np.sqrt(3)))
    else:
        color_contrast = 0.0
    values = {
        **{f"candidate_{key}": value for key, value in candidate_geometry.items()},
        **{f"independent_{key}": value for key, value in independent_geometry.items()},
        "dice_candidate_independent": dice(candidate, independent),
        "iou_candidate_independent": iou(candidate, independent),
        "boundary_f1": boundary_f1(candidate, independent),
        "centroid_shift": float(np.hypot(cy - iy, cx - ix)),
        "area_difference": abs(candidate_area - independent_area),
        "independent_confidence": independent_confidence,
        "image_edge_alignment": edge_alignment,
        "region_color_contrast": color_contrast,
        "candidate_smaller_fraction": candidate_smaller_fraction,
        "independent_image_edge_alignment": independent_edge_alignment,
    }
    feature_vector = np.asarray(
        [
            float(not candidate.any()),
            float(candidate_area < 0.003 or candidate_area > 0.65),
            candidate_geometry["fragmentation"],
            candidate_geometry["border_contact"],
            1 - candidate_geometry["compactness"],
            1 - values["dice_candidate_independent"],
            1 - values["boundary_f1"],
            values["centroid_shift"],
            values["area_difference"],
            1 - independent_confidence,
            1 / (1 + edge_alignment),
            1 / (1 + 8 * color_contrast),
            candidate_area,
            min(1.0, candidate_geometry["component_count"] / 5),
            candidate_smaller_fraction,
            independent_area,
            1 - independent_geometry["compactness"],
            min(1.0, independent_geometry["component_count"] / 5),
            independent_geometry["border_contact"],
            1 / (1 + independent_edge_alignment),
        ],
        dtype=float,
    )
    return feature_vector, values


def fit_policy(
    feature_rows: np.ndarray,
    labels: np.ndarray,
    target_bad_recall: float,
    training_feature_rows: np.ndarray | None = None,
    training_labels: np.ndarray | None = None,
) -> RiskPolicy:
    fit_rows = training_feature_rows if training_feature_rows is not None else feature_rows
    fit_labels = training_labels if training_labels is not None else labels
    means = fit_rows.mean(axis=0)
    scales = fit_rows.std(axis=0)
    scales[scales < 1e-6] = 1.0
    x = (fit_rows - means) / scales
    weights = np.zeros(x.shape[1], dtype=float)
    intercept = 0.0
    positive_weight = max(1.0, float((fit_labels == 0).sum() / max(1, (fit_labels == 1).sum())))
    sample_weights = np.where(fit_labels == 1, positive_weight, 1.0)
    for _ in range(1800):
        logits = np.clip(x @ weights + intercept, -30, 30)
        probabilities = 1 / (1 + np.exp(-logits))
        errors = (probabilities - fit_labels) * sample_weights
        weights -= 0.035 * ((x.T @ errors) / len(x) + 0.01 * weights)
        intercept -= 0.035 * errors.mean()
    calibration_x = (feature_rows - means) / scales
    risks = 1 / (1 + np.exp(-np.clip(calibration_x @ weights + intercept, -30, 30)))
    positives = risks[labels == 1]
    candidates = np.unique(np.concatenate(([0.0, 1.0], risks)))
    valid = [threshold for threshold in candidates if float((positives >= threshold).mean()) >= target_bad_recall]
    threshold = max(valid) if valid else 0.0
    good_rows = feature_rows[labels == 0]
    guards = {
        "rough_boundary": float(np.quantile(good_rows[:, FEATURE_NAMES.index("low_compactness")], 0.95)),
        "missing_candidate_smaller_fraction": float(np.quantile(good_rows[:, FEATURE_NAMES.index("candidate_smaller_fraction")], 0.60)),
        "missing_disagreement": float(np.quantile(good_rows[:, FEATURE_NAMES.index("disagreement")], 0.45)),
        "missing_boundary_disagreement": float(np.quantile(good_rows[:, FEATURE_NAMES.index("boundary_disagreement")], 0.45)),
        "guard_risk_floor_fraction": 0.30,
        "strong_fragmentation": float(max(0.05, np.quantile(good_rows[:, FEATURE_NAMES.index("fragmentation")], 0.90))),
        "strong_disagreement": float(np.quantile(good_rows[:, FEATURE_NAMES.index("disagreement")], 0.90)),
        "strong_boundary_disagreement": float(np.quantile(good_rows[:, FEATURE_NAMES.index("boundary_disagreement")], 0.45)),
        "strong_missing_candidate_smaller": float(np.quantile(good_rows[:, FEATURE_NAMES.index("candidate_smaller_fraction")], 0.70)),
        "strong_missing_disagreement": float(np.quantile(good_rows[:, FEATURE_NAMES.index("disagreement")], 0.55)),
        "strong_missing_area_difference": float(np.quantile(good_rows[:, FEATURE_NAMES.index("area_difference")], 0.85)),
    }
    return RiskPolicy(means, scales, weights, float(intercept), float(threshold), target_bad_recall, guards)


def fit_correction_policy(
    feature_rows: np.ndarray,
    candidate_dice: np.ndarray,
    correction_dice: np.ndarray,
    minimum_gain: float = 0.05,
    minimum_result_dice: float = 0.55,
    minimum_precision: float = 0.80,
    training_feature_rows: np.ndarray | None = None,
    training_candidate_dice: np.ndarray | None = None,
    training_correction_dice: np.ndarray | None = None,
) -> CorrectionPolicy:
    labels = ((correction_dice - candidate_dice) >= minimum_gain) & (correction_dice >= minimum_result_dice)
    fit_rows = training_feature_rows if training_feature_rows is not None else feature_rows
    fit_candidate_dice = training_candidate_dice if training_candidate_dice is not None else candidate_dice
    fit_correction_dice = training_correction_dice if training_correction_dice is not None else correction_dice
    fit_labels = ((fit_correction_dice - fit_candidate_dice) >= minimum_gain) & (fit_correction_dice >= minimum_result_dice)
    means = fit_rows.mean(axis=0)
    scales = fit_rows.std(axis=0)
    scales[scales < 1e-6] = 1.0
    x = (fit_rows - means) / scales
    weights = np.zeros(x.shape[1], dtype=float)
    intercept = 0.0
    positive_weight = max(1.0, float((~fit_labels).sum() / max(1, fit_labels.sum())))
    sample_weights = np.where(fit_labels, positive_weight, 1.0)
    for _ in range(2200):
        probabilities = 1 / (1 + np.exp(-np.clip(x @ weights + intercept, -30, 30)))
        errors = (probabilities - fit_labels.astype(float)) * sample_weights
        weights -= 0.025 * ((x.T @ errors) / len(x) + 0.015 * weights)
        intercept -= 0.025 * errors.mean()
    calibration_x = (feature_rows - means) / scales
    probabilities = 1 / (1 + np.exp(-np.clip(calibration_x @ weights + intercept, -30, 30)))
    plausible = np.asarray([CorrectionPolicy._quality_plausible(row) for row in feature_rows])
    probabilities = np.where(plausible, probabilities, 0.0)
    valid: list[tuple[int, float, float]] = []
    for threshold in np.unique(np.concatenate(([0.0, 1.0], probabilities))):
        selected = probabilities >= threshold
        proposals = int(selected.sum())
        true_proposals = int(np.logical_and(selected, labels).sum())
        precision = true_proposals / max(1, proposals)
        if true_proposals >= 2 and precision >= minimum_precision:
            valid.append((proposals, float(threshold), precision))
    rules: list[dict[str, object]] = []
    if valid:
        proposals, threshold, precision = max(valid, key=lambda item: (item[0], item[2]))
        enabled = True
    else:
        conditions: list[tuple[np.ndarray, dict[str, object]]] = []
        for feature_index, feature_name in enumerate(FEATURE_NAMES):
            for condition_threshold in np.unique(np.quantile(feature_rows[:, feature_index], np.linspace(0.1, 0.9, 9))):
                for operator in (">=", "<="):
                    mask = feature_rows[:, feature_index] >= condition_threshold if operator == ">=" else feature_rows[:, feature_index] <= condition_threshold
                    if 2 <= int(mask.sum()) < len(mask):
                        conditions.append(
                            (mask, {"feature": feature_name, "operator": operator, "threshold": float(condition_threshold)})
                        )
        rule_candidates: list[tuple[int, float, int, list[dict[str, object]]]] = []
        for first_index, (first_mask, first_condition) in enumerate(conditions):
            for second_mask, second_condition in conditions[first_index + 1 :]:
                if first_condition["feature"] == second_condition["feature"]:
                    continue
                selected = first_mask & second_mask & plausible
                selected_count = int(selected.sum())
                true_count = int(np.logical_and(selected, labels).sum())
                rule_precision = true_count / max(1, selected_count)
                if selected_count >= 2 and true_count >= 2 and rule_precision >= minimum_precision:
                    rule_candidates.append((true_count, rule_precision, selected_count, [first_condition, second_condition]))
        if rule_candidates:
            true_count, precision, proposals, rule_conditions = max(
                rule_candidates, key=lambda item: (item[0], item[1], -item[2])
            )
            rules = [{"conditions": rule_conditions, "true_proposals": true_count}]
            threshold, enabled = 0.5, True
        else:
            proposals, threshold, precision, enabled = 0, 1.1, 0.0, False
    return CorrectionPolicy(
        means=means,
        scales=scales,
        coefficients=weights,
        intercept=float(intercept),
        threshold=float(threshold),
        minimum_gain=minimum_gain,
        minimum_result_dice=minimum_result_dice,
        calibration_precision=float(precision),
        calibration_proposals=int(proposals),
        enabled=enabled,
        rules=rules,
    )


def build_correction(candidate: np.ndarray, independent: np.ndarray) -> tuple[np.ndarray, str]:
    """Conservatively repair the candidate without access to a reference mask."""
    candidate_area = geometry(candidate)["area_ratio"]
    independent_area = geometry(independent)["area_ratio"]
    candidate_center = centroid(candidate)
    independent_center = centroid(independent)
    center_shift = float(np.hypot(candidate_center[0] - independent_center[0], candidate_center[1] - independent_center[1]))
    if center_shift >= 0.12 and abs(candidate_area - independent_area) <= 0.10:
        return independent.copy(), "shift_replace"
    if candidate_area >= independent_area * 1.15:
        return candidate & dilate(independent, 4), "consensus_trim_r4"
    if independent_area >= candidate_area * 1.15:
        return candidate | (independent & dilate(candidate, 8)), "local_expand_r8"
    return independent.copy(), "consensus_replace"


def analyze_case(
    case_id: str,
    image: np.ndarray,
    candidate: np.ndarray,
    independent: np.ndarray | None,
    independent_confidence: float,
    policy: RiskPolicy,
    correction_policy: CorrectionPolicy | None = None,
    second_opinion_version: str = "color-spatial-naive-bayes/1.0",
) -> dict[str, object]:
    """Analyze without a reference mask. This boundary is enforced by the public signature."""
    started = time.perf_counter()
    trace: list[dict[str, object]] = []
    hard_guard_reasons: list[str] = []
    correction_benefit_probability: float | None = None
    validate_start = time.perf_counter()
    valid = image.ndim == 3 and candidate.ndim == 2 and image.shape[:2] == candidate.shape
    trace.append({"tool": "Input Validator", "latency_ms": round((time.perf_counter() - validate_start) * 1000, 3), "status": "ok" if valid else "invalid"})
    if not valid or not candidate.any():
        risk = 1.0
        decision = "HUMAN_REVIEW"
        measurements = {"candidate_area_ratio": float(candidate.mean()) if candidate.ndim == 2 else 0.0}
        explanation = (
            "Potential pathology coverage failure: the candidate mask is empty or structurally invalid. "
            "The case requires researcher review; expensive disagreement analysis was skipped."
        )
    else:
        if independent is None:
            raise ValueError("A valid candidate requires an independent prediction")
        geometry_start = time.perf_counter()
        features, measurements = inspect_features(image, candidate, independent, independent_confidence)
        trace.append({"tool": "Mask Geometry Inspector", "latency_ms": round((time.perf_counter() - geometry_start) * 1000, 3), "status": "ok"})
        trace.append({"tool": "Independent Segmentation", "latency_ms": 0.0, "status": "cached"})
        trace.append({"tool": "Disagreement Analyzer", "latency_ms": 0.0, "status": "ok"})
        decision_start = time.perf_counter()
        risk = policy.risk(features)
        hard_guard_reasons = policy.guard_reasons(features, risk)
        suspicious = risk >= policy.threshold or bool(hard_guard_reasons)
        if correction_policy is not None and correction_policy.enabled:
            correction_benefit_probability = correction_policy.benefit_probability(features)
            measurements["correction_benefit_probability"] = correction_benefit_probability
        if not suspicious:
            decision = "AUTO_ACCEPT"
        elif (
            correction_policy is not None
            and correction_policy.enabled
            and correction_benefit_probability is not None
            and correction_benefit_probability >= correction_policy.threshold
            and independent.any()
        ):
            decision = "PROPOSE_CORRECTION"
        else:
            decision = "HUMAN_REVIEW"
        strongest = sorted(
            ((name, float(value)) for name, value in zip(FEATURE_NAMES, features)), key=lambda item: item[1], reverse=True
        )[:2]
        evidence = " and ".join(name.replace("_", " ") for name, _ in strongest)
        if hard_guard_reasons:
            guard_text = " and ".join(hard_guard_reasons)
            explanation = f"A calibrated safety guard fired for {guard_text}; risk-model score {risk:.2f}. The case cannot be auto-accepted."
        else:
            explanation = (
                f"Risk {risk:.2f} is {'above' if suspicious else 'below'} the calibrated {policy.threshold:.2f} threshold; "
                f"the strongest signals are {evidence}."
            )
        trace.append({"tool": "Decision Agent", "latency_ms": round((time.perf_counter() - decision_start) * 1000, 3), "status": "ok"})
        if decision == "PROPOSE_CORRECTION":
            trace.append({"tool": "Correction Tool", "latency_ms": 0.0, "status": "proposed_conservative_fusion"})
            explanation += " The proposed correction requires researcher approval and never overwrites the candidate mask."
    total_ms = (time.perf_counter() - started) * 1000
    return {
        "case_id": case_id,
        "decision": decision,
        "risk_score": round(risk, 6),
        "confidence": round(abs(risk - 0.5) * 2, 6),
        "explanation": explanation,
        "measurements": {key: round(float(value), 6) for key, value in measurements.items()},
        "tool_trace": trace + [{"tool": "Audit Logger", "latency_ms": 0.0, "status": "recorded"}],
        "runtime": {
            "latency_ms": round(total_ms, 3),
            "model_calls": 0 if not valid or not candidate.any() else 1,
            "api_calls": 0,
            "input_tokens": None,
            "output_tokens": None,
            "token_source": "unavailable_not_used",
            "estimated_cost_usd": 0.0,
        },
        "model_versions": {
            "policy": policy.version,
            "second_opinion": second_opinion_version,
            "correction_policy": correction_policy.version if correction_policy is not None else None,
        },
        "thresholds": {
            "risk": policy.threshold,
            **policy.safety_guards,
            "correction_benefit": correction_policy.threshold if correction_policy is not None else None,
        },
        "safety_guard_reasons": hard_guard_reasons,
        "review_contract": {
            "research_use_only": True,
            "researcher_final_mask_owner": True,
            "researcher_action_required": decision != "AUTO_ACCEPT",
            "candidate_overwrite_permitted": False,
        },
    }
