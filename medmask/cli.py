from __future__ import annotations

import argparse
import json
from pathlib import Path

from .benchmark import download_dataset, locate_dataset
from .config import DEFAULT_DATA_ROOT, DEFAULT_PUBLIC_ROOT, DEFAULT_RUNTIME_ROOT, BenchmarkConfig
from .evaluate import run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(prog="medmask", description="MedMask Sentinel benchmark tools")
    subcommands = parser.add_subparsers(dest="command", required=True)
    download = subcommands.add_parser("download", help="Download and extract Kvasir-SEG")
    download.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    evaluate = subcommands.add_parser("evaluate", help="Run calibration and held-out evaluation")
    evaluate.add_argument("--dataset-root", type=Path)
    evaluate.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    evaluate.add_argument("--output-root", type=Path, default=DEFAULT_RUNTIME_ROOT)
    evaluate.add_argument("--public-root", type=Path, default=DEFAULT_PUBLIC_ROOT)
    evaluate.add_argument("--seed", type=int, default=BenchmarkConfig.seed)
    evaluate.add_argument("--image-size", type=int, default=BenchmarkConfig.image_size)
    evaluate.add_argument("--second-opinion-model", type=Path)
    args = parser.parse_args()
    if args.command == "download":
        print(download_dataset(args.data_root))
        return
    dataset_root = locate_dataset(args.dataset_root) if args.dataset_root else download_dataset(args.data_root)
    report = run_evaluation(
        dataset_root,
        args.output_root,
        args.public_root,
        BenchmarkConfig(seed=args.seed, image_size=args.image_size),
        args.second_opinion_model,
    )
    print(json.dumps(report["metrics"], indent=2))


if __name__ == "__main__":
    main()
