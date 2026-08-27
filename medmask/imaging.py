from __future__ import annotations

from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def load_image(path: Path, size: int) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB").resize((size, size), Image.Resampling.BILINEAR))


def load_mask(path: Path, size: int) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("L").resize((size, size), Image.Resampling.NEAREST)) >= 128


def save_rgb(path: Path, image: np.ndarray, size: int = 320) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image.astype(np.uint8), "RGB").resize((size, size), Image.Resampling.BILINEAR).save(path, quality=84)


def save_mask(path: Path, mask: np.ndarray, size: int = 320) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.fromarray((mask.astype(np.uint8) * 255), "L").resize((size, size), Image.Resampling.NEAREST)
    image.save(path, optimize=True)


def shift_mask(mask: np.ndarray, dy: int, dx: int) -> np.ndarray:
    result = np.zeros_like(mask)
    height, width = mask.shape
    src_y0, src_y1 = max(0, -dy), min(height, height - dy)
    src_x0, src_x1 = max(0, -dx), min(width, width - dx)
    dst_y0, dst_y1 = max(0, dy), min(height, height + dy)
    dst_x0, dst_x1 = max(0, dx), min(width, width + dx)
    result[dst_y0:dst_y1, dst_x0:dst_x1] = mask[src_y0:src_y1, src_x0:src_x1]
    return result


def _neighbor_stack(mask: np.ndarray, radius: int) -> list[np.ndarray]:
    padded = np.pad(mask, radius, mode="constant", constant_values=False)
    h, w = mask.shape
    return [padded[y : y + h, x : x + w] for y in range(radius * 2 + 1) for x in range(radius * 2 + 1)]


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    return np.logical_or.reduce(_neighbor_stack(mask, radius))


def erode(mask: np.ndarray, radius: int) -> np.ndarray:
    return np.logical_and.reduce(_neighbor_stack(mask, radius))


def smooth_mask(mask: np.ndarray) -> np.ndarray:
    image = Image.fromarray(mask.astype(np.uint8) * 255, "L").filter(ImageFilter.MedianFilter(5))
    return np.asarray(image) >= 128


def boundary(mask: np.ndarray) -> np.ndarray:
    return mask & ~erode(mask, 1)


def dice(a: np.ndarray, b: np.ndarray) -> float:
    denom = int(a.sum()) + int(b.sum())
    return 1.0 if denom == 0 else float(2 * np.logical_and(a, b).sum() / denom)


def iou(a: np.ndarray, b: np.ndarray) -> float:
    union = int(np.logical_or(a, b).sum())
    return 1.0 if union == 0 else float(np.logical_and(a, b).sum() / union)


def centroid(mask: np.ndarray) -> tuple[float, float]:
    points = np.argwhere(mask)
    if len(points) == 0:
        return 0.5, 0.5
    y, x = points.mean(axis=0)
    h, w = mask.shape
    return float(y / max(1, h - 1)), float(x / max(1, w - 1))


def connected_components(mask: np.ndarray) -> tuple[int, list[np.ndarray]]:
    seen = np.zeros_like(mask, dtype=bool)
    components: list[np.ndarray] = []
    h, w = mask.shape
    for sy, sx in np.argwhere(mask):
        if seen[sy, sx]:
            continue
        component = np.zeros_like(mask, dtype=bool)
        queue: deque[tuple[int, int]] = deque([(int(sy), int(sx))])
        seen[sy, sx] = True
        while queue:
            y, x = queue.popleft()
            component[y, x] = True
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    queue.append((ny, nx))
        components.append(component)
    return len(components), components


def geometry(mask: np.ndarray) -> dict[str, float]:
    h, w = mask.shape
    area = int(mask.sum())
    count, components = connected_components(mask)
    perimeter = int(boundary(mask).sum()) if area else 0
    cy, cx = centroid(mask)
    border = int(mask[0].sum() + mask[-1].sum() + mask[:, 0].sum() + mask[:, -1].sum())
    largest = max((int(c.sum()) for c in components), default=0)
    compactness = (4 * np.pi * area / max(1, perimeter * perimeter)) if area else 0.0
    return {
        "area_ratio": area / (h * w),
        "component_count": float(count),
        "fragmentation": 0.0 if area == 0 else 1.0 - largest / area,
        "border_contact": border / max(1, perimeter),
        "compactness": float(min(1.0, compactness)),
        "centroid_y": cy,
        "centroid_x": cx,
    }


def boundary_f1(a: np.ndarray, b: np.ndarray, tolerance: int = 2) -> float:
    ba, bb = boundary(a), boundary(b)
    if not ba.any() and not bb.any():
        return 1.0
    close_a = np.logical_and(ba, dilate(bb, tolerance)).sum() / max(1, ba.sum())
    close_b = np.logical_and(bb, dilate(ba, tolerance)).sum() / max(1, bb.sum())
    return float(2 * close_a * close_b / max(1e-9, close_a + close_b))
