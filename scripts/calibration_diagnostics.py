from __future__ import annotations

import argparse
from collections import defaultdict

import numpy as np

from medmask.benchmark import case_seed, corruption_plan, dataset_pairs, download_dataset, split_pairs
from medmask.config import DEFAULT_DATA_ROOT, BenchmarkConfig
from medmask.imaging import load_image, load_mask
from medmask.benchmark import corrupt_mask
from medmask.evaluate import _calibrate_second_opinion
from medmask.qa import FEATURE_NAMES, fit_policy, inspect_features
from medmask.second_opinion import ColorSpatialModel


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibration-only feature diagnostics; the test split is never loaded")
    parser.add_argument("--seed", type=int, default=20260901)
    args = parser.parse_args()
    config = BenchmarkConfig(seed=args.seed)
    dataset_root = download_dataset(DEFAULT_DATA_ROOT)
    splits = split_pairs(dataset_pairs(dataset_root), config)
    train = [(load_image(image, config.image_size), load_mask(mask, config.image_size)) for image, mask in splits["train"]]
    model = ColorSpatialModel.fit(train)
    calibration = [(image.stem, load_image(image, config.image_size), load_mask(mask, config.image_size)) for image, mask in splits["calibration"]]
    _calibrate_second_opinion(model, calibration)
    calibration_ids = [image.stem for image, _ in splits["calibration"]]
    plan = corruption_plan(calibration_ids, config, split_offset=11)
    rows: list[np.ndarray] = []
    labels: list[int] = []
    kinds: list[str] = []
    for case_id, image, reference in calibration:
        kind = plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        independent, confidence = model.predict(image)
        features, _ = inspect_features(image, candidate, independent, confidence)
        rows.append(features)
        labels.append(int(kind != "none"))
        kinds.append(kind)
    values = np.asarray(rows)
    labels_array = np.asarray(labels)
    policy = fit_policy(values, labels_array, config.target_bad_recall)
    print(f"Calibration-only diagnostics: seed={config.seed}, cases={len(rows)}, bad={int(labels_array.sum())}; test split not loaded")
    for index, name in enumerate(FEATURE_NAMES):
        good = values[labels_array == 0, index]
        bad = values[labels_array == 1, index]
        print(
            f"{name:28s} good q10/50/90={np.quantile(good,[.1,.5,.9]).round(4)} "
            f"bad q10/50/90={np.quantile(bad,[.1,.5,.9]).round(4)}"
        )
    grouped: dict[str, list[np.ndarray]] = defaultdict(list)
    for kind, row in zip(kinds, rows):
        if kind != "none":
            grouped[kind].append(row)
    print("\nCorruption medians:")
    for kind, group in sorted(grouped.items()):
        median = np.median(np.asarray(group), axis=0)
        strongest = sorted(zip(FEATURE_NAMES, median), key=lambda item: item[1], reverse=True)[:5]
        print(kind, ", ".join(f"{name}={value:.3f}" for name, value in strongest))
    risks = np.asarray([policy.risk(row) for row in values])
    guard_flags = np.asarray([bool(policy.guard_reasons(row)) for row in values])
    alerts = (risks >= policy.threshold) | guard_flags
    print("\nFrozen calibration policy:")
    print(f"risk_threshold={policy.threshold:.6f}, guards={policy.safety_guards}")
    print(
        f"bad_recall={alerts[labels_array == 1].mean():.4f}, "
        f"good_alert_rate={alerts[labels_array == 0].mean():.4f}, "
        f"guard_only_cases={int((guard_flags & (risks < policy.threshold)).sum())}"
    )


if __name__ == "__main__":
    main()
