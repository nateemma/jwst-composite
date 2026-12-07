"""Scaling and stretching of image data. Pure functions on numpy arrays."""

from __future__ import annotations

import numpy as np


def clip_scale(data: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Linearly map ``lo`` → 0 and ``hi`` → 1, clipping outside. NaN stays NaN."""
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        raise ValueError(f"invalid clip limits lo={lo} hi={hi}")
    out = (np.asarray(data, dtype=np.float32) - np.float32(lo)) / np.float32(hi - lo)
    return np.clip(out, 0.0, 1.0, out=out)


def block_reduce(arr: np.ndarray, n: int) -> np.ndarray:
    """NaN-aware mean over n×n blocks of the first two axes (edges trimmed)."""
    if n <= 1:
        return arr
    ny, nx = arr.shape[0] // n, arr.shape[1] // n
    trimmed = arr[: ny * n, : nx * n]
    shaped = trimmed.reshape(ny, n, nx, n, *arr.shape[2:])
    if np.issubdtype(arr.dtype, np.floating):
        with np.errstate(invalid="ignore"):
            finite = np.isfinite(shaped)
            total = np.where(finite, shaped, 0).sum(axis=(1, 3), dtype=np.float64)
            count = finite.sum(axis=(1, 3))
            out = np.where(count > 0, total / np.maximum(count, 1), np.nan)
        return out.astype(arr.dtype)
    return shaped.mean(axis=(1, 3)).round().astype(arr.dtype)


def lupton_asinh(
    rgb: np.ndarray,
    footprint: np.ndarray | None = None,
    soft: float = 0.05,
    white_percentile: float = 99.8,
    black_percentile: float = 0.0,
) -> np.ndarray:
    """Asinh stretch on luminance that keeps every pixel's R:G:B ratios.

    ``rgb`` is un-stretched (H, W, 3), non-negative. Returns display values in 0–1.
    Luminance at ``black_percentile`` maps to 0 and at ``white_percentile`` to 1 (both
    measured inside ``footprint``) before the asinh curve. Each pixel's three channels are
    multiplied by the same factor, and channels that would exceed 1 are scaled down
    together, so hue and saturation are unchanged (Constitution Principle I).
    """
    if soft <= 0:
        raise ValueError("soft must be > 0")
    rgb = np.nan_to_num(np.asarray(rgb, dtype=np.float32), nan=0.0)
    np.maximum(rgb, 0.0, out=rgb)
    lum = rgb.mean(axis=2)
    sample = lum[footprint] if footprint is not None else lum
    sample = sample[sample > 0]
    if sample.size:
        black, white = (float(v) for v in np.percentile(sample, [black_percentile, white_percentile]))
    else:
        black, white = 0.0, 1.0
    if black_percentile <= 0:
        black = 0.0
    if white <= black:
        white = black + 1.0
    x = np.clip((lum - np.float32(black)) / np.float32(white - black), 0.0, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        # output luminance f(x); scale every channel by f(x) / L
        factor = np.arcsinh(x / soft) / np.arcsinh(1.0 / soft) / lum
    factor = np.where(x > 0, factor, 0.0).astype(np.float32)
    out = rgb * factor[..., None]
    peak = out.max(axis=2, keepdims=True)
    np.divide(out, peak, out=out, where=peak > 1.0)
    return out
