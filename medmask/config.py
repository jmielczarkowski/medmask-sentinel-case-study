from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data"
DEFAULT_RUNTIME_ROOT = PROJECT_ROOT / "telemetry" / "runtime"
DEFAULT_PUBLIC_ROOT = PROJECT_ROOT / "frontend" / "runtime"


@dataclass(frozen=True)
class BenchmarkConfig:
    seed: int = 20260901
    image_size: int = 128
    train_fraction: float = 0.65
    calibration_fraction: float = 0.175
    bad_fraction: float = 0.15
    target_bad_recall: float = 1.0
    demo_case_limit: int = 48

    def to_dict(self) -> dict[str, int | float]:
        return asdict(self)


CORRUPTION_TYPES = (
    "missing_mask",
    "under_segmentation",
    "over_segmentation",
    "shifted_mask",
    "missing_component",
    "false_additional_region",
    "damaged_boundary",
)

DECISIONS = ("AUTO_ACCEPT", "PROPOSE_CORRECTION", "HUMAN_REVIEW")
