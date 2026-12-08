"""Colourising greyscale layers, and colour metrics.

A filter's contribution is ``intensity × colour``: brightness changes, hue and saturation
do not (Constitution Principle I).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from jwstcomp.filters import RGB



def luminance(rgb: np.ndarray) -> np.ndarray:
    """Mean of the three channels (the quantity the final stretch acts on)."""
    return np.asarray(rgb).mean(axis=-1)


def colourise(intensity: np.ndarray, colour: Sequence[float]) -> np.ndarray:
    """(H, W) intensity → (H, W, 3) RGB = intensity × colour. NaN becomes 0."""
    i = np.nan_to_num(np.asarray(intensity, dtype=np.float32), nan=0.0)
    return i[..., None] * np.asarray(colour, dtype=np.float32)


# ---- colour metrics (used by tests and tools) ----------------------------------------


def hue_deg(rgb: np.ndarray) -> np.ndarray:
    """HSV hue in degrees for (..., 3) RGB."""
    rgb = np.asarray(rgb, dtype=np.float64)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(axis=-1), rgb.min(axis=-1)
    d = mx - mn
    with np.errstate(divide="ignore", invalid="ignore"):
        h = np.where(
            mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)
        )
    return np.where(d > 0, h * 60.0, 0.0)


def hue_distance(a: np.ndarray, b) -> np.ndarray:
    d = np.abs(np.asarray(a) - np.asarray(b)) % 360
    return np.minimum(d, 360 - d)


def saturation(rgb: np.ndarray) -> np.ndarray:
    """HSV saturation for (..., 3) RGB."""
    rgb = np.asarray(rgb, dtype=np.float64)
    mx = rgb.max(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(mx > 0, (mx - rgb.min(axis=-1)) / mx, 0.0)
