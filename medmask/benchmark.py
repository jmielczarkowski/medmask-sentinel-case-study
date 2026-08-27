from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.request
import urllib.error
import zipfile
from pathlib import Path

import numpy as np

from .config import CORRUPTION_TYPES, BenchmarkConfig
from .imaging import connected_components, dilate, erode, shift_mask


DATASET_URL = "https://datasets.simula.no/downloads/kvasir-seg.zip"


def stakeholder_failure_family(kind: str) -> str:
    """Map technical benchmark probes to the two stakeholder-facing families."""
    if kind in {"missing_mask", "under_segmentation", "missing_component"}:
        return "pathology_coverage_failure"
    if kind in {"over_segmentation", "shifted_mask", "false_additional_region", "damaged_boundary"}:
        return "incorrect_boundary"
    if kind == "none":
        return "no_injected_failure"
    raise ValueError(f"Unknown corruption type: {kind}")


def download_dataset(data_root: Path) -> Path:
    downloads = data_root / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    archive = downloads / "kvasir-seg.zip"
    extracted = data_root / "raw" / "kvasir-seg"
    if not archive.exists():
        print(f"Downloading Kvasir-SEG from {DATASET_URL} ...")
        try:
            urllib.request.urlretrieve(DATASET_URL, archive)
        except urllib.error.URLError as error:
            # Some managed Windows Python installs lack the host CA bundle while
            # the OS-native curl trust store remains valid.
            if archive.exists():
                archive.unlink()
            try:
                subprocess.run(["curl", "-L", "--fail", "--output", str(archive), DATASET_URL], check=True)
            except (FileNotFoundError, subprocess.CalledProcessError):
                raise RuntimeError(f"Dataset download failed: {error}") from error
    if not extracted.exists():
        extracted.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as source:
            source.extractall(extracted)
    return locate_dataset(extracted)


def locate_dataset(root: Path) -> Path:
    for candidate in (root, *root.rglob("images")):
        base = candidate.parent if candidate.name.lower() == "images" else candidate
        if (base / "images").is_dir() and (base / "masks").is_dir():
            return base
    raise FileNotFoundError(f"Could not find Kvasir-SEG images/ and masks/ below {root}")


def dataset_pairs(dataset_root: Path) -> list[tuple[Path, Path]]:
    images = {p.stem: p for p in (dataset_root / "images").iterdir() if p.is_file()}
    masks = {p.stem: p for p in (dataset_root / "masks").iterdir() if p.is_file()}
    names = sorted(images.keys() & masks.keys())
    if not names:
        raise ValueError("No matching Kvasir-SEG image/mask pairs were found")
    return [(images[name], masks[name]) for name in names]


def split_pairs(pairs: list[tuple[Path, Path]], config: BenchmarkConfig) -> dict[str, list[tuple[Path, Path]]]:
    rng = np.random.default_rng(config.seed)
    order = rng.permutation(len(pairs))
    train_end = int(len(pairs) * config.train_fraction)
    calibration_end = train_end + int(len(pairs) * config.calibration_fraction)
    return {
        "train": [pairs[i] for i in order[:train_end]],
        "calibration": [pairs[i] for i in order[train_end:calibration_end]],
        "test": [pairs[i] for i in order[calibration_end:]],
    }


def corruption_plan(case_ids: list[str], config: BenchmarkConfig, split_offset: int = 0) -> dict[str, str]:
    rng = np.random.default_rng(config.seed + 101 + split_offset)
    count = round(len(case_ids) * config.bad_fraction)
    selected = rng.choice(len(case_ids), size=count, replace=False)
    result = {case_id: "none" for case_id in case_ids}
    for index, selected_index in enumerate(selected):
        result[case_ids[int(selected_index)]] = CORRUPTION_TYPES[index % len(CORRUPTION_TYPES)]
    return result


def corrupt_mask(mask: np.ndarray, kind: str, seed: int) -> np.ndarray:
    if kind == "none":
        return mask.copy()
    if kind == "missing_mask":
        return np.zeros_like(mask)
    h, w = mask.shape
    # Failures are intentionally material enough for a reviewer-visible QA
    # benchmark: roughly a 10% linear erosion/dilation or 25% translation.
    scale = max(3, min(h, w) // 10)
    if kind == "under_segmentation":
        return erode(mask, scale)
    if kind == "over_segmentation":
        return dilate(mask, scale)
    if kind == "shifted_mask":
        return shift_mask(mask, h // 4, -w // 5)
    if kind == "missing_component":
        count, components = connected_components(mask)
        if count > 1:
            ordered = sorted(components, key=lambda item: int(item.sum()), reverse=True)
            return np.logical_or.reduce(ordered[:-1]) if len(ordered) > 1 else ordered[0]
        ys, xs = np.where(mask)
        if not len(xs):
            return mask.copy()
        split = int(np.median(xs))
        result = mask.copy()
        result[:, split:] = False
        return result
    if kind == "false_additional_region":
        rng = np.random.default_rng(seed)
        result = mask.copy()
        yy, xx = np.ogrid[:h, :w]
        for _ in range(20):
            cy, cx = int(rng.integers(h // 8, h * 7 // 8)), int(rng.integers(w // 8, w * 7 // 8))
            ry, rx = max(3, h // 9), max(3, w // 9)
            blob = ((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2 <= 1
            if np.logical_and(dilate(mask, 2), blob).sum() == 0:
                return result | blob
        return result | (shift_mask(mask, h // 3, w // 3) & ~dilate(mask, 2))
    if kind == "damaged_boundary":
        result = mask.copy()
        edge_points = np.argwhere(mask & ~erode(mask, 2))
        if len(edge_points):
            rng = np.random.default_rng(seed)
            yy, xx = np.ogrid[:h, :w]
            for point in edge_points[rng.choice(len(edge_points), size=min(5, len(edge_points)), replace=False)]:
                cy, cx = point
                bite = (yy - cy) ** 2 + (xx - cx) ** 2 <= (scale * 1.4) ** 2
                result[bite] = False
        return result
    raise ValueError(f"Unknown corruption type: {kind}")


def case_seed(case_id: str, base_seed: int) -> int:
    digest = hashlib.sha256(f"{base_seed}:{case_id}".encode()).hexdigest()
    return int(digest[:8], 16)


def write_split_manifest(splits: dict[str, list[tuple[Path, Path]]], path: Path, config: BenchmarkConfig) -> None:
    payload = {
        "seed": config.seed,
        "integrity": "References are listed for dataset preparation/evaluation only and are never passed to qa.analyze_case.",
        "splits": {name: [image.stem for image, _ in pairs] for name, pairs in splits.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
