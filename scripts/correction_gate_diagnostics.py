from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from medmask.benchmark import case_seed, corrupt_mask, corruption_plan, dataset_pairs, download_dataset, split_pairs
from medmask.config import DEFAULT_DATA_ROOT, BenchmarkConfig
from medmask.deep_second_opinion import LRASPPSecondOpinion
from medmask.imaging import dice, load_image, load_mask
from medmask.qa import build_correction, fit_correction_policy, inspect_features


def main() -> None:
    parser = argparse.ArgumentParser(description="Fit and inspect the correction gate without loading the test split")
    parser.add_argument("model", type=Path)
    parser.add_argument("--seed", type=int, default=20260901)
    parser.add_argument("--image-size", type=int, default=128)
    args = parser.parse_args()
    config = BenchmarkConfig(seed=args.seed, image_size=args.image_size)
    splits = split_pairs(dataset_pairs(download_dataset(DEFAULT_DATA_ROOT)), config)
    train = [
        (image.stem, load_image(image, config.image_size), load_mask(mask, config.image_size))
        for image, mask in splits["train"]
    ]
    calibration = [
        (image.stem, load_image(image, config.image_size), load_mask(mask, config.image_size))
        for image, mask in splits["calibration"]
    ]
    model = LRASPPSecondOpinion.load(args.model)
    train_probabilities = model.predict_probability_batch([image for _, image, _ in train])
    probabilities = model.predict_probability_batch([image for _, image, _ in calibration])
    train_predictions = [probability >= model.metadata.probability_threshold for probability in train_probabilities]
    predictions = [probability >= model.metadata.probability_threshold for probability in probabilities]
    train_confidences = [float(np.mean(np.abs(probability - 0.5)) * 2) for probability in train_probabilities]
    confidences = [float(np.mean(np.abs(probability - 0.5)) * 2) for probability in probabilities]
    train_plan = corruption_plan([case_id for case_id, _, _ in train], config, split_offset=3)
    train_features = []
    train_candidate_scores = []
    train_correction_scores = []
    for (case_id, image, reference), prediction, confidence in zip(train, train_predictions, train_confidences):
        kind = train_plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        row, _ = inspect_features(image, candidate, prediction, confidence)
        correction, _ = build_correction(candidate, prediction)
        train_features.append(row)
        train_candidate_scores.append(dice(candidate, reference))
        train_correction_scores.append(dice(correction, reference))
    plan = corruption_plan([case_id for case_id, _, _ in calibration], config, split_offset=11)
    features = []
    candidate_scores = []
    correction_scores = []
    kinds = []
    for (case_id, image, reference), prediction, confidence in zip(calibration, predictions, confidences):
        kind = plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        row, _ = inspect_features(image, candidate, prediction, confidence)
        features.append(row)
        candidate_scores.append(dice(candidate, reference))
        correction, _ = build_correction(candidate, prediction)
        correction_scores.append(dice(correction, reference))
        kinds.append(kind)
    rows = np.asarray(features)
    before = np.asarray(candidate_scores)
    after = np.asarray(correction_scores)
    policy = fit_correction_policy(
        rows,
        before,
        after,
        training_feature_rows=np.asarray(train_features),
        training_candidate_dice=np.asarray(train_candidate_scores),
        training_correction_dice=np.asarray(train_correction_scores),
    )
    probabilities = np.asarray([policy.benefit_probability(row) for row in rows])
    selected = probabilities >= policy.threshold if policy.enabled else np.zeros(len(rows), dtype=bool)
    beneficial = ((after - before) >= policy.minimum_gain) & (after >= policy.minimum_result_dice)
    print(f"Calibration-only correction gate: seed={config.seed}, cases={len(rows)}, test=0")
    print(f"beneficial_cases={int(beneficial.sum())}")
    print(policy.to_dict())
    print("top_gate_scores:")
    for index in np.argsort(probabilities)[::-1][:20]:
        print(
            f"  score={probabilities[index]:.4f} beneficial={bool(beneficial[index])} type={kinds[index]} "
            f"before={before[index]:.4f} after={after[index]:.4f} gain={after[index]-before[index]:+.4f}"
        )
    print(
        f"selected={int(selected.sum())}, precision={np.logical_and(selected, beneficial).sum()/max(1,selected.sum()):.4f}, "
        f"benefit_recall={np.logical_and(selected, beneficial).sum()/max(1,beneficial.sum()):.4f}"
    )
    if selected.any():
        print(
            f"selected_mean_before={before[selected].mean():.4f}, selected_mean_after={after[selected].mean():.4f}, "
            f"selected_mean_gain={(after[selected]-before[selected]).mean():+.4f}"
        )
        print("selected_failure_types=", {kind: sum(selected[index] and kinds[index] == kind for index in range(len(kinds))) for kind in sorted(set(kinds))})


if __name__ == "__main__":
    main()
