from __future__ import annotations

import csv
import json
import shutil
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .benchmark import (
    case_seed,
    corrupt_mask,
    corruption_plan,
    dataset_pairs,
    split_pairs,
    stakeholder_failure_family,
    write_split_manifest,
)
from .config import BenchmarkConfig
from .imaging import dice, iou, load_image, load_mask, save_mask, save_rgb
from .qa import analyze_case, build_correction, fit_correction_policy, fit_policy, inspect_features
from .second_opinion import ColorSpatialModel


def _load_pairs(pairs: list[tuple[Path, Path]], size: int) -> list[tuple[str, np.ndarray, np.ndarray]]:
    return [(image_path.stem, load_image(image_path, size), load_mask(mask_path, size)) for image_path, mask_path in pairs]


def _calibrate_second_opinion(model: ColorSpatialModel, samples: list[tuple[str, np.ndarray, np.ndarray]]) -> None:
    scores = [model.score(image) for _, image, _ in samples]
    pooled = np.concatenate([score.ravel()[::8] for score in scores])
    candidates = np.unique(np.quantile(pooled, np.linspace(0.58, 0.985, 24)))
    best_threshold, best_dice = 0.0, -1.0
    for threshold in candidates:
        scores_for_threshold = [dice(score >= threshold, reference) for score, (_, _, reference) in zip(scores, samples)]
        mean_dice = float(np.mean(scores_for_threshold))
        if mean_dice > best_dice:
            best_threshold, best_dice = float(threshold), mean_dice
    model.threshold = best_threshold


def _risk_coverage(cases: list[dict[str, object]]) -> list[dict[str, float]]:
    points: list[dict[str, float]] = []
    bad_total = sum(bool(case["is_bad"]) for case in cases)
    for threshold in np.linspace(0, 1, 21):
        alerted = [
            case for case in cases
            if float(case["risk_score"]) >= threshold or bool(case.get("safety_guard_reasons"))
        ]
        bad_alerted = sum(bool(case["is_bad"]) for case in alerted)
        points.append(
            {
                "risk_threshold": round(float(threshold), 2),
                "auto_accept_coverage": round(1 - len(alerted) / len(cases), 4),
                "bad_mask_recall": round(bad_alerted / max(1, bad_total), 4),
            }
        )
    return points


def _metrics(cases: list[dict[str, object]]) -> dict[str, object]:
    total = len(cases)
    bad = [case for case in cases if case["is_bad"]]
    alerts = [case for case in cases if case["decision"] != "AUTO_ACCEPT"]
    corrections = [case for case in cases if case["decision"] == "PROPOSE_CORRECTION"]
    bad_accepted = [case for case in bad if case["decision"] == "AUTO_ACCEPT"]
    before = [float(case["dice_candidate_reference"]) for case in corrections]
    after = [float(case["dice_correction_reference"]) for case in corrections]
    independent_scores = [float(case["dice_independent_reference"]) for case in cases if case["second_opinion_ran"]]
    return {
        "total_cases": total,
        "bad_masks": len(bad),
        "auto_accepted": sum(case["decision"] == "AUTO_ACCEPT" for case in cases),
        "proposed_corrections": len(corrections),
        "human_review": sum(case["decision"] == "HUMAN_REVIEW" for case in cases),
        "detected_bad_masks": len(bad) - len(bad_accepted),
        "bad_masks_incorrectly_accepted": len(bad_accepted),
        "bad_mask_recall": round((len(bad) - len(bad_accepted)) / max(1, len(bad)), 4),
        "alert_precision": round(sum(bool(case["is_bad"]) for case in alerts) / max(1, len(alerts)), 4),
        "workload_reduction": round(sum(case["decision"] == "AUTO_ACCEPT" for case in cases) / total, 4),
        "review_rate": round(len(alerts) / total, 4),
        "average_latency_ms": round(float(np.mean([case["runtime"]["latency_ms"] for case in cases])), 3),
        "estimated_cost_per_case_usd": 0.0,
        "mean_second_opinion_dice": round(float(np.mean(independent_scores)), 4),
        "mean_correction_dice_before": round(float(np.mean(before)), 4) if before else None,
        "mean_correction_dice_after": round(float(np.mean(after)), 4) if after else None,
        "correction_success_rate": round(
            sum(float(case["dice_correction_reference"]) - float(case["dice_candidate_reference"]) >= 0.05 for case in corrections)
            / max(1, len(corrections)),
            4,
        ) if corrections else None,
        "mean_correction_dice_gain": round(float(np.mean(np.asarray(after) - np.asarray(before))), 4) if after else None,
        "decision_distribution": dict(Counter(str(case["decision"]) for case in cases)),
        "corruption_distribution": dict(Counter(str(case["corruption_type"]) for case in cases)),
    }


def _select_demo_cases(cases: list[dict[str, object]], limit: int) -> list[dict[str, object]]:
    """Keep the demo risk-led while guaranteeing the three stakeholder scenarios."""
    ranked = sorted(cases, key=lambda case: (case["decision"] == "AUTO_ACCEPT", -float(case["risk_score"])))
    required: list[dict[str, object]] = []

    def first_matching(predicate) -> None:
        match = next((case for case in ranked if predicate(case)), None)
        if match is not None and all(existing["case_id"] != match["case_id"] for existing in required):
            required.append(match)

    first_matching(
        lambda case: case["decision"] == "HUMAN_REVIEW"
        and case.get("stakeholder_failure_family") == "pathology_coverage_failure"
    )
    first_matching(
        lambda case: case["decision"] == "PROPOSE_CORRECTION"
        and case.get("stakeholder_failure_family") == "incorrect_boundary"
    )
    low_risk = min(
        (case for case in cases if case["decision"] == "AUTO_ACCEPT" and not bool(case["is_bad"])),
        key=lambda case: float(case["risk_score"]),
        default=None,
    )
    if low_risk is not None and all(existing["case_id"] != low_risk["case_id"] for existing in required):
        required.append(low_risk)

    selected = list(required)
    for case in ranked:
        if len(selected) >= limit:
            break
        if all(existing["case_id"] != case["case_id"] for existing in selected):
            selected.append(case)
    return selected[:limit]


def run_evaluation(
    dataset_root: Path,
    output_root: Path,
    public_root: Path,
    config: BenchmarkConfig,
    second_opinion_path: Path | None = None,
) -> dict[str, object]:
    started = time.perf_counter()
    pairs = dataset_pairs(dataset_root)
    splits = split_pairs(pairs, config)
    output_root.mkdir(parents=True, exist_ok=True)
    write_split_manifest(splits, output_root / "split_manifest.json", config)

    print(f"Loading {len(splits['train'])} train and {len(splits['calibration'])} calibration cases ...")
    train = _load_pairs(splits["train"], config.image_size)
    calibration = _load_pairs(splits["calibration"], config.image_size)
    if second_opinion_path is not None:
        from .deep_second_opinion import LRASPPSecondOpinion

        model = LRASPPSecondOpinion.load(second_opinion_path)
        if model.metadata.seed != config.seed or model.metadata.image_size != config.image_size:
            raise ValueError("Deep model seed/image size must match the benchmark split to preserve isolation")
        train_probabilities = model.predict_probability_batch([image for _, image, _ in train])
        calibration_probabilities = model.predict_probability_batch([image for _, image, _ in calibration])
        train_predictions = [probability >= model.metadata.probability_threshold for probability in train_probabilities]
        train_confidences = [float(np.mean(np.abs(probability - 0.5)) * 2) for probability in train_probabilities]
        calibration_predictions = [probability >= model.metadata.probability_threshold for probability in calibration_probabilities]
        calibration_confidences = [float(np.mean(np.abs(probability - 0.5)) * 2) for probability in calibration_probabilities]
        second_opinion_metadata = asdict(model.metadata)
        second_opinion_version = model.version
    else:
        model = ColorSpatialModel.fit([(image, reference) for _, image, reference in train])
        _calibrate_second_opinion(model, calibration)
        train_predicted = [model.predict(image) for _, image, _ in train]
        predicted = [model.predict(image) for _, image, _ in calibration]
        train_predictions = [item[0] for item in train_predicted]
        train_confidences = [item[1] for item in train_predicted]
        calibration_predictions = [item[0] for item in predicted]
        calibration_confidences = [item[1] for item in predicted]
        second_opinion_metadata = model.to_dict()
        second_opinion_version = model.version

    train_plan = corruption_plan([case_id for case_id, _, _ in train], config, split_offset=3)
    training_features: list[np.ndarray] = []
    training_labels: list[int] = []
    training_candidate_dice: list[float] = []
    training_correction_dice: list[float] = []
    for (case_id, image, reference), independent, confidence in zip(train, train_predictions, train_confidences):
        kind = train_plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        features, _ = inspect_features(image, candidate, independent, confidence)
        correction, _ = build_correction(candidate, independent)
        training_features.append(features)
        training_labels.append(int(kind != "none"))
        training_candidate_dice.append(dice(candidate, reference))
        training_correction_dice.append(dice(correction, reference))

    calibration_plan = corruption_plan([case_id for case_id, _, _ in calibration], config, split_offset=11)
    calibration_features: list[np.ndarray] = []
    calibration_labels: list[int] = []
    calibration_candidate_dice: list[float] = []
    calibration_correction_dice: list[float] = []
    for (case_id, image, reference), independent, confidence in zip(calibration, calibration_predictions, calibration_confidences):
        kind = calibration_plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        features, _ = inspect_features(image, candidate, independent, confidence)
        calibration_features.append(features)
        calibration_labels.append(int(kind != "none"))
        calibration_candidate_dice.append(dice(candidate, reference))
        correction, _ = build_correction(candidate, independent)
        calibration_correction_dice.append(dice(correction, reference))
    policy = fit_policy(
        np.asarray(calibration_features),
        np.asarray(calibration_labels),
        config.target_bad_recall,
    )
    correction_policy = fit_correction_policy(
        np.asarray(calibration_features),
        np.asarray(calibration_candidate_dice),
        np.asarray(calibration_correction_dice),
        training_feature_rows=np.asarray(training_features),
        training_candidate_dice=np.asarray(training_candidate_dice),
        training_correction_dice=np.asarray(training_correction_dice),
    )
    print(
        f"Correction gate: enabled={correction_policy.enabled} threshold={correction_policy.threshold:.4f} "
        f"calibration_precision={correction_policy.calibration_precision:.3f} proposals={correction_policy.calibration_proposals}"
    )

    print(f"Evaluating held-out test split ({len(splits['test'])} cases) ...")
    test = _load_pairs(splits["test"], config.image_size)
    test_plan = corruption_plan([case_id for case_id, _, _ in test], config, split_offset=29)
    prediction_indexes = [index for index, (case_id, _, _) in enumerate(test) if test_plan[case_id] != "missing_mask"]
    prediction_started = time.perf_counter()
    if second_opinion_path is not None:
        predicted_probabilities = model.predict_probability_batch([test[index][1] for index in prediction_indexes])
        predicted_values = [
            (probability >= model.metadata.probability_threshold, float(np.mean(np.abs(probability - 0.5)) * 2))
            for probability in predicted_probabilities
        ]
    else:
        predicted_values = [model.predict(test[index][1]) for index in prediction_indexes]
    prediction_ms_per_case = (time.perf_counter() - prediction_started) * 1000 / max(1, len(prediction_indexes))
    prediction_by_index = dict(zip(prediction_indexes, predicted_values))
    cases: list[dict[str, object]] = []
    cached_arrays: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}
    runtime_rows: list[dict[str, object]] = []
    for test_index, (case_id, image, reference) in enumerate(test):
        kind = test_plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        independent, independent_confidence = prediction_by_index.get(
            test_index, (np.zeros_like(reference), 0.0)
        )
        correction, correction_strategy = build_correction(candidate, independent)
        # Predictions are precomputed in batches for stable demo latency.
        prediction_ms = prediction_ms_per_case if test_index in prediction_by_index else 0.0
        result = analyze_case(
            case_id,
            image,
            candidate,
            independent,
            independent_confidence,
            policy,
            correction_policy,
            second_opinion_version,
        )
        result["runtime"]["latency_ms"] = round(float(result["runtime"]["latency_ms"]) + prediction_ms, 3)
        for item in result["tool_trace"]:
            if item["tool"] == "Independent Segmentation":
                item["latency_ms"] = round(prediction_ms, 3)
        is_bad = kind != "none"
        result.update(
            {
                "split": "test",
                "is_bad": is_bad,
                "second_opinion_ran": test_index in prediction_by_index,
                "corruption_type": kind,
                "stakeholder_failure_family": stakeholder_failure_family(kind),
                "integration_contract": {
                    "upstream_inputs": ["original_image", "final_binary_candidate_mask"],
                    "upstream_model_internals_required": False,
                    "reference_available_at_inference": False,
                },
                "review_contract": {
                    "research_use_only": True,
                    "researcher_final_mask_owner": True,
                    "researcher_action_required": result["decision"] != "AUTO_ACCEPT",
                    "candidate_overwrite_permitted": False,
                },
                "dice_candidate_reference": round(dice(candidate, reference), 6),
                "iou_candidate_reference": round(iou(candidate, reference), 6),
                "dice_independent_reference": round(dice(independent, reference), 6),
                "iou_independent_reference": round(iou(independent, reference), 6),
                "correction_strategy": correction_strategy if result["decision"] == "PROPOSE_CORRECTION" else None,
                "dice_correction_reference": round(dice(correction, reference), 6) if result["decision"] == "PROPOSE_CORRECTION" else None,
                "iou_correction_reference": round(iou(correction, reference), 6) if result["decision"] == "PROPOSE_CORRECTION" else None,
            }
        )
        cases.append(result)
        cached_arrays[case_id] = (image, candidate, independent, correction, reference)
        runtime_rows.append(
            {
                "case_id": case_id,
                "analyzed_at": datetime.now(timezone.utc).isoformat(),
                "decision": result["decision"],
                "latency_ms": result["runtime"]["latency_ms"],
                "model_calls": result["runtime"]["model_calls"],
                "api_calls": 0,
                "input_tokens": "",
                "output_tokens": "",
                "token_source": "unavailable_not_used",
                "estimated_cost_usd": 0.0,
                "tools": "|".join(str(item["tool"]) for item in result["tool_trace"]),
            }
        )

    attempted_metrics = _metrics(cases)
    attempted_proposals = int(attempted_metrics["proposed_corrections"])
    release_passed = bool(
        attempted_proposals > 0
        and attempted_metrics["correction_success_rate"] is not None
        and float(attempted_metrics["correction_success_rate"]) >= 0.80
        and attempted_metrics["mean_correction_dice_gain"] is not None
        and float(attempted_metrics["mean_correction_dice_gain"]) > 0
    )
    correction_release_assessment = {
        "minimum_success_rate": 0.80,
        "requires_positive_mean_dice_gain": True,
        "attempted_proposals": attempted_proposals,
        "attempted_success_rate": attempted_metrics["correction_success_rate"],
        "attempted_mean_dice_gain": attempted_metrics["mean_correction_dice_gain"],
        "passed": release_passed,
        "shipped_correction_enabled": release_passed,
    }
    if not release_passed:
        correction_policy.enabled = False
        for case in cases:
            if case["decision"] != "PROPOSE_CORRECTION":
                continue
            case["correction_gate_attempted"] = True
            case["decision"] = "HUMAN_REVIEW"
            case["explanation"] += " Correction proposal was withheld because the held-out release gate failed."
            for trace_item in case["tool_trace"]:
                if trace_item["tool"] == "Correction Tool":
                    trace_item["status"] = "withheld_by_release_gate"
            for runtime_row in runtime_rows:
                if runtime_row["case_id"] == case["case_id"]:
                    runtime_row["decision"] = "HUMAN_REVIEW"
    metrics = _metrics(cases)
    qa_release_assessment = {
        "minimum_bad_mask_recall": 0.95,
        "current_bad_mask_recall": metrics["bad_mask_recall"],
        "current_alert_precision": metrics["alert_precision"],
        "current_auto_accept_coverage": metrics["workload_reduction"],
        "passed": bool(float(metrics["bad_mask_recall"]) >= 0.95),
        "shipped_policy_promoted": bool(float(metrics["bad_mask_recall"]) >= 0.95),
        "status": "release_candidate" if float(metrics["bad_mask_recall"]) >= 0.95 else "experimental_not_promoted",
    }
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "benchmark": {
            "name": "Kvasir-SEG controlled synthetic failure benchmark",
            "dataset_cases": len(pairs),
            "split_sizes": {key: len(value) for key, value in splits.items()},
            "config": config.to_dict(),
            "ground_truth_policy": "References are used only for training/calibration and offline evaluation; qa.analyze_case cannot receive a reference mask.",
        },
        "models": {
            "second_opinion": second_opinion_metadata,
            "risk_policy": policy.to_dict(),
            "correction_policy": correction_policy.to_dict(),
        },
        "metrics": metrics,
        "qa_release_assessment": qa_release_assessment,
        "correction_release_assessment": correction_release_assessment,
        "risk_coverage": _risk_coverage(cases),
        "cases": cases,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    (output_root / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (output_root / "model.json").write_text(json.dumps(report["models"], indent=2), encoding="utf-8")
    with (output_root / "case_runtime.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(runtime_rows[0]))
        writer.writeheader()
        writer.writerows(runtime_rows)

    if public_root.exists():
        shutil.rmtree(public_root)
    cases_root = public_root / "cases"
    selected = _select_demo_cases(cases, config.demo_case_limit)
    exported: list[dict[str, object]] = []
    for case in selected:
        case_id = str(case["case_id"])
        image, candidate, independent, correction, reference = cached_arrays[case_id]
        folder = cases_root / case_id
        save_rgb(folder / "image.jpg", image)
        save_mask(folder / "candidate.png", candidate)
        save_mask(folder / "independent.png", independent)
        save_mask(folder / "correction.png", correction)
        save_mask(folder / "reference.png", reference)
        exported_case = dict(case)
        exported_case["assets"] = {
            "image": f"/runtime/cases/{case_id}/image.jpg",
            "candidate": f"/runtime/cases/{case_id}/candidate.png",
            "independent": f"/runtime/cases/{case_id}/independent.png",
            "correction": f"/runtime/cases/{case_id}/correction.png",
            "reference": f"/runtime/cases/{case_id}/reference.png",
        }
        exported.append(exported_case)
    public_report = {key: value for key, value in report.items() if key not in ("models", "cases")}
    public_report["cases"] = exported
    public_root.mkdir(parents=True, exist_ok=True)
    (public_root / "demo.json").write_text(json.dumps(public_report, indent=2), encoding="utf-8")
    return report
