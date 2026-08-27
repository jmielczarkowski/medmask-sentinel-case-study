from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from medmask.benchmark import case_seed, corrupt_mask, corruption_plan, dataset_pairs, download_dataset, split_pairs
from medmask.config import DEFAULT_DATA_ROOT, BenchmarkConfig
from medmask.deep_second_opinion import LRASPPSecondOpinion
from medmask.imaging import centroid, dice, dilate, geometry, load_image, load_mask, smooth_mask


def correction_candidates(candidate: np.ndarray, independent: np.ndarray) -> dict[str, np.ndarray]:
    values = {"independent": independent, "smooth_candidate": smooth_mask(candidate)}
    for radius in (2, 4, 6, 8):
        values[f"trim_r{radius}"] = candidate & dilate(independent, radius)
        values[f"expand_r{radius}"] = candidate | (independent & dilate(candidate, radius))
    candidate_area = geometry(candidate)["area_ratio"]
    independent_area = geometry(independent)["area_ratio"]
    candidate_center = centroid(candidate)
    independent_center = centroid(independent)
    center_shift = float(np.hypot(candidate_center[0] - independent_center[0], candidate_center[1] - independent_center[1]))
    if center_shift >= 0.12 and abs(candidate_area - independent_area) <= 0.10:
        adaptive = independent
    elif candidate_area >= independent_area * 1.15:
        adaptive = values["trim_r4"]
    elif independent_area >= candidate_area * 1.15:
        adaptive = values["expand_r8"]
    else:
        adaptive = independent
    values["adaptive"] = adaptive
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare correction strategies on calibration only")
    parser.add_argument("model", type=Path)
    parser.add_argument("--seed", type=int, default=20260901)
    parser.add_argument("--image-size", type=int, default=128)
    args = parser.parse_args()
    config = BenchmarkConfig(seed=args.seed, image_size=args.image_size)
    splits = split_pairs(dataset_pairs(download_dataset(DEFAULT_DATA_ROOT)), config)
    calibration = [
        (image.stem, load_image(image, config.image_size), load_mask(mask, config.image_size))
        for image, mask in splits["calibration"]
    ]
    model = LRASPPSecondOpinion.load(args.model)
    probabilities = model.predict_probability_batch([image for _, image, _ in calibration])
    predictions = [probability >= model.metadata.probability_threshold for probability in probabilities]
    plan = corruption_plan([case_id for case_id, _, _ in calibration], config, split_offset=11)
    rows: dict[str, list[tuple[float, float, str]]] = {}
    for (case_id, _, reference), independent in zip(calibration, predictions):
        kind = plan[case_id]
        candidate = corrupt_mask(reference, kind, case_seed(case_id, config.seed))
        before = dice(candidate, reference)
        for name, correction in correction_candidates(candidate, independent).items():
            rows.setdefault(name, []).append((before, dice(correction, reference), kind))
    print(f"Calibration-only correction strategies: seed={config.seed}, cases={len(calibration)}, test=0")
    for name, values in rows.items():
        before = np.asarray([item[0] for item in values])
        after = np.asarray([item[1] for item in values])
        beneficial = (after - before >= 0.05) & (after >= 0.55)
        print(
            f"{name:18s} beneficial={beneficial.sum():2d} mean_gain={np.mean(after-before):+.4f} "
            f"positive_gain={np.mean(after>before):.3f} best_gain={np.max(after-before):+.4f}"
        )
        for kind in sorted(set(item[2] for item in values)):
            selected = np.asarray([item[2] == kind for item in values])
            if kind != "none":
                print(f"  {kind:24s} n={selected.sum():2d} mean_gain={np.mean((after-before)[selected]):+.4f}")


if __name__ == "__main__":
    main()
