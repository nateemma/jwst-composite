"""Segmentation masks. A source is either present or not: label numbers carry no weight."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter


def binary_mask(labels: np.ndarray) -> np.ndarray:
    """True where a segmentation map has any source (label > 0). NaN counts as no source."""
    labels = np.asarray(labels)
    if np.issubdtype(labels.dtype, np.floating):
        return np.nan_to_num(labels, nan=0.0) > 0
    return labels > 0


def feather(mask: np.ndarray, pixels: float = 2.0) -> np.ndarray:
    """Soften mask edges with a Gaussian of ``pixels`` sigma; returns uint8 0–255.

    Pixels well inside a source stay at 255 and pixels far outside stay at 0.
    """
    m = np.asarray(mask, dtype=np.float32)
    if pixels > 0:
        m = gaussian_filter(m, sigma=pixels, mode="constant")
        # keep the interior fully opaque: only the outside edge is softened
        m = np.maximum(m, np.asarray(mask, dtype=np.float32))
    return np.clip(np.round(m * 255.0), 0, 255).astype(np.uint8)


def mask_weight(mask_u8: np.ndarray) -> np.ndarray:
    """uint8 mask → float32 weight in 0–1."""
    return mask_u8.astype(np.float32) / np.float32(255.0)
