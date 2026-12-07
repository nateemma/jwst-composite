"""Blend modes on un-stretched RGB (research.md R2).

Every mode is ``out = base + alpha × (f(base, layer) − base)``; alpha already includes
opacity, mask, footprint and gate.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from jwstcomp.colour import luminance

BlendFn = Callable[[np.ndarray, np.ndarray], np.ndarray]


def _c(x: np.ndarray) -> np.ndarray:
    return np.clip(x, 0.0, 1.0)


def _overlay(b, s):
    bc, sc = _c(b), _c(s)
    return np.where(bc <= 0.5, 2 * bc * sc, 1 - 2 * (1 - bc) * (1 - sc))


def _soft_light(b, s):
    bc, sc = _c(b), _c(s)
    d = np.where(bc <= 0.25, ((16 * bc - 12) * bc + 4) * bc, np.sqrt(bc))
    return np.where(sc <= 0.5, bc - (1 - 2 * sc) * bc * (1 - bc), bc + (2 * sc - 1) * (d - bc))


BLEND_MODES: dict[str, BlendFn] = {
    "add": lambda b, s: b + s,
    "screen": lambda b, s: b + s - np.minimum(b, 1.0) * np.minimum(s, 1.0),
    "normal": lambda b, s: s,
    "lighten": np.maximum,
    "darken": np.minimum,
    "multiply": lambda b, s: b * s,
    "overlay": _overlay,
    "soft_light": _soft_light,
    "subtract": lambda b, s: np.maximum(b - s, 0.0),
}


def apply_layer(base: np.ndarray, layer: np.ndarray, alpha: np.ndarray, mode: str) -> np.ndarray:
    """Blend ``layer`` onto ``base`` (both (H, W, 3)) with per-pixel ``alpha`` (H, W).

    Modifies and returns ``base``.
    """
    fn = BLEND_MODES[mode]
    blended = fn(base, layer)
    if np.shares_memory(blended, layer) or np.shares_memory(blended, base):
        blended = blended.copy()  # never modify the caller's layer in place
    blended -= base
    blended *= alpha[..., None]
    base += blended
    return base


def gate_mask(base: np.ndarray, layer_level: np.ndarray, threshold: float) -> np.ndarray:
    """Where both the base (normalised by its 99.5th percentile luminance) and the layer
    level (0–1) exceed ``threshold``."""
    lum = luminance(base)
    positive = lum[lum > 0]
    scale = float(np.percentile(positive, 99.5)) if positive.size else 1.0
    return (lum / (scale or 1.0) > threshold) & (layer_level > threshold)
