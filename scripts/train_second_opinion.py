from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from medmask.benchmark import dataset_pairs, download_dataset, split_pairs
from medmask.config import DEFAULT_DATA_ROOT, PROJECT_ROOT, BenchmarkConfig
from medmask.deep_second_opinion import train_lraspp
from medmask.evaluate import _calibrate_second_opinion
from medmask.imaging import dice, load_image, load_mask
from medmask.second_opinion import ColorSpatialModel


def load_samples(pairs: list[tuple[Path, Path]], size: int) -> list[tuple[str, np.ndarray, np.ndarray]]:
    return [(image.stem, load_image(image, size), load_mask(mask, size)) for image, mask in pairs]


def main() -> None:
    parser = argparse.ArgumentParser(description="Train LR-ASPP using train/calibration only; the test split is not loaded")
    parser.add_argument("--seed", type=int, default=20260901)
    parser.add_argument("--image-size", type=int, default=128)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--head-only", action="store_true", help="Disable domain adaptation of the final backbone blocks")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = BenchmarkConfig(seed=args.seed, image_size=args.image_size)
    splits = split_pairs(dataset_pairs(download_dataset(DEFAULT_DATA_ROOT)), config)
    train = load_samples(splits["train"], config.image_size)
    calibration = load_samples(splits["calibration"], config.image_size)
    print(f"Leakage boundary: loaded train={len(train)}, calibration={len(calibration)}, test=0")

    baseline = ColorSpatialModel.fit([(image, reference) for _, image, reference in train])
    _calibrate_second_opinion(baseline, calibration)
    baseline_dice = float(np.mean([dice(baseline.predict(image)[0], reference) for _, image, reference in calibration]))
    print(f"classical_baseline_calibration_dice={baseline_dice:.4f}")

    model = train_lraspp(train, calibration, config.seed, epochs=args.epochs, domain_adapt=not args.head_only)
    output = args.output or PROJECT_ROOT / "models" / f"lraspp_seed{config.seed}.pt"
    model.save(output)
    print(f"saved={output}")
    print(f"selected_calibration_dice={model.metadata.calibration_mean_dice:.4f}")
    print(f"improvement_vs_classical={model.metadata.calibration_mean_dice - baseline_dice:+.4f}")


if __name__ == "__main__":
    main()
