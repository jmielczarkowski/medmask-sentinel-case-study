from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .imaging import smooth_mask


def _color_bins(image: np.ndarray, bins: int) -> np.ndarray:
    reduced = np.minimum(bins - 1, image.astype(np.int32) * bins // 256)
    return (reduced[..., 0] * bins + reduced[..., 1]) * bins + reduced[..., 2]


@dataclass
class ColorSpatialModel:
    bins: int
    log_color_odds: np.ndarray
    log_spatial_odds: np.ndarray
    threshold: float = 0.0
    version: str = "color-spatial-naive-bayes/1.0"

    @classmethod
    def fit(cls, samples: list[tuple[np.ndarray, np.ndarray]], bins: int = 12) -> "ColorSpatialModel":
        if not samples:
            raise ValueError("Training samples are required")
        h, w = samples[0][1].shape
        fg = np.ones(bins**3, dtype=np.float64) * 2
        bg = np.ones(bins**3, dtype=np.float64) * 2
        spatial_fg = np.ones((h, w), dtype=np.float64) * 2
        spatial_total = np.ones((h, w), dtype=np.float64) * 4
        for image, mask in samples:
            indexes = _color_bins(image, bins)
            fg += np.bincount(indexes[mask].ravel(), minlength=bins**3)
            bg += np.bincount(indexes[~mask].ravel(), minlength=bins**3)
            spatial_fg += mask
            spatial_total += 1
        log_color_odds = np.log(fg / fg.sum()) - np.log(bg / bg.sum())
        spatial_probability = np.clip(spatial_fg / spatial_total, 0.01, 0.99)
        log_spatial_odds = np.log(spatial_probability / (1 - spatial_probability))
        return cls(bins=bins, log_color_odds=log_color_odds, log_spatial_odds=log_spatial_odds)

    def score(self, image: np.ndarray) -> np.ndarray:
        indexes = _color_bins(image, self.bins)
        return self.log_color_odds[indexes] + 0.55 * self.log_spatial_odds

    def predict(self, image: np.ndarray) -> tuple[np.ndarray, float]:
        scores = self.score(image)
        prediction = smooth_mask(scores >= self.threshold)
        separation = float(np.mean(np.abs(1 / (1 + np.exp(-np.clip(scores - self.threshold, -20, 20))) - 0.5)) * 2)
        return prediction, separation

    def to_dict(self) -> dict[str, object]:
        return {
            "bins": self.bins,
            "log_color_odds": self.log_color_odds.tolist(),
            "log_spatial_odds": self.log_spatial_odds.tolist(),
            "threshold": self.threshold,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "ColorSpatialModel":
        return cls(
            bins=int(value["bins"]),
            log_color_odds=np.asarray(value["log_color_odds"], dtype=np.float64),
            log_spatial_odds=np.asarray(value["log_spatial_odds"], dtype=np.float64),
            threshold=float(value["threshold"]),
            version=str(value["version"]),
        )
