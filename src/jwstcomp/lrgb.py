"""Luminance–colour (LRGB) combination on linear planar images (research.md R1–R3).

Brightness comes from the background ``B``; colour is the chromaticity of the colour image
``C`` (``C / mean(C)``), applied with a per-pixel strength ``w`` from the colour signal:

    out_c = (1 − w)·B_c + w·L_B·(1 + k·(C_c / L_C − 1))

so ``mean_c(out) = L_B`` everywhere (Constitution v1.2.0, Principles I–II).
"""

from __future__ import annotations

import numpy as np

from jwstcomp.stretch import percentile_or, run_strips, sample_positive

SIGNAL_SOFTNESS = 10.0  # asinh rise of the strength map between the low and high percentiles
MAX_CHROMA = 3.0  # with mean-normalised chroma, a pure primary reaches 3
STRIP_ROWS = 512


def signal_limits(lum_c: np.ndarray, footprint: np.ndarray | None,
                  percentiles: tuple[float, float]) -> tuple[float, float]:
    """(lo, hi) colour luminance at the given percentiles of its positive values."""
    sample = sample_positive(lum_c, footprint)
    lo = float(percentile_or(sample, percentiles[0], 0.0))
    hi = float(percentile_or(sample, percentiles[1], 1.0))
    if not hi > lo:
        hi = lo + max(abs(lo), 1e-12)
    return lo, hi


def strength_map(lum_c: np.ndarray, footprint: np.ndarray | None, lo: float, hi: float) -> np.ndarray:
    """Colour strength 0–1: 0 at or below ``lo``, 1 at or above ``hi``, asinh between;
    0 outside ``footprint``. Monotonic in ``lum_c``."""
    x = (np.asarray(lum_c, dtype=np.float32) - np.float32(lo)) * np.float32(SIGNAL_SOFTNESS / (hi - lo))
    np.clip(x, 0.0, SIGNAL_SOFTNESS, out=x)
    np.arcsinh(x, out=x)
    x *= np.float32(1.0 / np.arcsinh(SIGNAL_SOFTNESS))
    if footprint is not None:
        x[~footprint] = 0.0
    return x


def chroma_gain(chroma: np.ndarray, strength: float) -> np.ndarray:
    """Per-pixel saturation factor ``k`` for (3, …) mean-normalised ``chroma``.

    ``k = strength``, reduced where needed so that ``1 + k·(chroma − 1)`` stays within
    [0, MAX_CHROMA]: the colour moves towards white at constant hue and luminance, never
    clipping one channel (research.md R2).
    """
    k = np.full(chroma.shape[1:], np.float32(strength), dtype=np.float32)
    for spread, room in ((chroma.max(axis=0) - 1.0, MAX_CHROMA - 1.0), (1.0 - chroma.min(axis=0), 1.0)):
        limit = np.full_like(k, np.inf)
        np.divide(np.float32(room), spread, out=limit, where=spread > 0)
        np.minimum(k, limit, out=k)
    return k


def combine(background: np.ndarray, colour: np.ndarray, colour_footprint: np.ndarray | None,
            strength: float, percentiles: tuple[float, float], threads: int | None = None) -> np.ndarray:
    """LRGB of planar (3, H, W) float32 ``background`` and ``colour``, in place.

    ``background`` becomes the result (and is returned); ``colour`` is overwritten. Both must
    be ≥ 0 without NaN.
    """
    nch, h, _ = colour.shape
    lum_c = colour.mean(axis=0, dtype=np.float32)
    lo, hi = signal_limits(lum_c, colour_footprint, percentiles)
    w = strength_map(lum_c, colour_footprint, lo, hi)
    one = np.float32(1.0)

    def rows(y0, y1):
        c = colour[:, y0:y1]
        lc = lum_c[y0:y1]
        ww = w[y0:y1]
        safe = np.where(lc > 0, lc, one)
        c /= safe  # chroma (mean 1 where there is colour)
        c[:, lc <= 0] = 1.0  # no colour data: neutral
        k = chroma_gain(c, strength)
        c -= one
        c *= k
        c += one
        c *= ww  # w · chroma'
        b = background[:, y0:y1]
        lb = b.mean(axis=0, dtype=np.float32)
        b *= (one - ww)
        c *= lb
        b += c

    strips = [(y0, min(y0 + STRIP_ROWS, h)) for y0 in range(0, h, STRIP_ROWS)]
    run_strips(rows, strips, threads)
    return background
