"""Scaling and stretching of image data. Pure functions on numpy arrays."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np


def clip_scale(data: np.ndarray, lo: float, hi: float, clip_high: bool = True) -> np.ndarray:
    """Linearly map ``lo`` → 0 and ``hi`` → 1, clipping below 0 and (if ``clip_high``)
    above 1. NaN stays NaN."""
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        raise ValueError(f"invalid clip limits lo={lo} hi={hi}")
    out = (np.asarray(data, dtype=np.float32) - np.float32(lo)) / np.float32(hi - lo)
    if clip_high:
        return np.clip(out, 0.0, 1.0, out=out)
    return np.fmax(out, 0.0, out=out)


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


STATS_SAMPLE = 4_000_000


def sample_positive(values: np.ndarray, where: np.ndarray | None = None,
                    limit: int = STATS_SAMPLE) -> np.ndarray:
    """Positive values (inside ``where``) from an evenly strided sample of at most ``limit``
    pixels, for percentile statistics on very large images without copying them."""
    v = values.reshape(-1)
    step = max(1, v.size // limit)
    v = v[::step]
    if where is not None:
        v = v[where.reshape(-1)[::step]]
    return v[v > 0]


def percentile_or(sample: np.ndarray, q, default):
    if sample.size == 0:
        return default
    return np.percentile(sample, q)


def asinh_factor(
    lum: np.ndarray,
    footprint: np.ndarray | None = None,
    soft: float = 0.1,
    white_percentile: float = 99.8,
    black_percentile: float = 0.0,
) -> np.ndarray:
    """Per-pixel factor that maps luminance ``L`` to ``asinh`` display luminance.

    Multiply every channel by it: ratios (hue, saturation) are unchanged.
    Luminance at ``black_percentile`` maps to 0 and at ``white_percentile`` to 1 (both
    measured inside ``footprint``) before the asinh curve.
    """
    if soft <= 0:
        raise ValueError("soft must be > 0")
    black, white = asinh_limits(sample_positive(lum, footprint), white_percentile, black_percentile)
    return factor_from_limits(lum, black, white, soft)


def asinh_limits(sample: np.ndarray, white_percentile: float, black_percentile: float) -> tuple[float, float]:
    """(black, white) luminance from a sample of positive luminance values."""
    black, white = (float(v) for v in percentile_or(sample, [black_percentile, white_percentile], [0.0, 1.0]))
    if black_percentile <= 0:
        black = 0.0
    if white <= black:
        white = black + 1.0
    return black, white


def factor_from_limits(lum: np.ndarray, black: float, white: float, soft: float) -> np.ndarray:
    x = lum.astype(np.float32, copy=True)
    x -= np.float32(black)
    x /= np.float32(white - black)
    np.maximum(x, 0.0, out=x)
    x /= np.float32(soft)
    np.arcsinh(x, out=x)
    x /= np.float32(np.arcsinh(1.0 / soft))
    np.divide(x, lum, out=x, where=lum > 0)  # x is already 0 where lum <= black
    return x


def lupton_asinh(
    rgb: np.ndarray,
    footprint: np.ndarray | None = None,
    soft: float = 0.1,
    white_percentile: float = 99.8,
    black_percentile: float = 0.0,
) -> np.ndarray:
    """Asinh stretch on luminance that keeps every pixel's R:G:B ratios.

    ``rgb`` is un-stretched (H, W, 3), non-negative. Returns display values in 0–1.
    Channels that would exceed 1 are scaled down together, so hue and saturation are
    unchanged (Constitution Principle I). See ``asinh_factor``.
    """
    rgb = np.nan_to_num(np.asarray(rgb, dtype=np.float32), nan=0.0)
    np.maximum(rgb, 0.0, out=rgb)
    lum = rgb.mean(axis=2)
    out = rgb * asinh_factor(lum, footprint, soft, white_percentile, black_percentile)[..., None]
    peak = out.max(axis=2, keepdims=True)
    np.divide(out, peak, out=out, where=peak > 1.0)
    return out


DISPLAY_STRIP_ROWS = 1024


def planar_luminance_sample(planar: np.ndarray, footprint: np.ndarray | None,
                            limit: int = STATS_SAMPLE) -> np.ndarray:
    """``sample_positive`` of the luminance of a (3, H, W) image, without computing the
    full luminance image."""
    n = planar[0].size
    step = max(1, n // limit)
    lum = sum(planar[c].reshape(-1)[::step] for c in range(planar.shape[0])) / np.float32(planar.shape[0])
    if footprint is not None:
        lum = lum[footprint.reshape(-1)[::step]]
    return lum[lum > 0]


def planar_max_sample(planar: np.ndarray, footprint: np.ndarray | None,
                      limit: int = STATS_SAMPLE) -> np.ndarray:
    """Like ``planar_luminance_sample``, for each pixel's brightest channel."""
    n = planar[0].size
    step = max(1, n // limit)
    peak = np.max([planar[c].reshape(-1)[::step] for c in range(planar.shape[0])], axis=0)
    if footprint is not None:
        peak = peak[footprint.reshape(-1)[::step]]
    return peak[peak > 0]


DRIVES = ("mean", "max")


def display_uint8(
    planar: np.ndarray,
    footprint: np.ndarray | None = None,
    soft: float = 0.1,
    white_percentile: float = 99.8,
    black_percentile: float = 0.0,
    flip: bool = True,
    threads: int | None = None,
    clamp: bool = True,
    drive: str = "mean",
) -> np.ndarray:
    """``lupton_asinh`` for a planar (3, H, W) image, straight to 8-bit (H, W, 3).

    Limits come from a strided sample; the stretch itself runs in row strips on
    ``threads`` threads (numpy releases the GIL), so it needs only the output image plus a
    few strips of memory. ``planar`` is clamped to ≥ 0 (NaN → 0) in place (see
    ``clamp_planar``); pass ``clamp=False`` if that is already done, and ``planar`` is then
    only read. With ``flip``, row 0 of the output is the last FITS row (north up).

    ``drive="max"`` runs the curve on each pixel's brightest channel instead of the channel
    mean, so the white percentile is the share of pixels that reach full brightness in any
    channel: saturated colours keep their gradation instead of flattening at 255.
    """
    if soft <= 0:
        raise ValueError("soft must be > 0")
    if drive not in DRIVES:
        raise ValueError(f"drive must be one of {DRIVES}")
    nch, h, w = planar.shape
    image = np.empty((h, w, 3), dtype=np.uint8)

    def stretch(y0, y1):
        block = planar[:, y0:y1]
        lum = block.max(axis=0) if drive == "max" else block.mean(axis=0, dtype=np.float32)
        factor = factor_from_limits(lum, black, white, soft)
        del lum
        peak = block.max(axis=0)
        peak *= factor
        np.maximum(peak, 1.0, out=peak)
        np.divide(factor, peak, out=factor)  # include the clip-by-max
        factor *= np.float32(255.0)
        rows = slice(h - y0 - 1, (h - y1 - 1) if y1 < h else None, -1) if flip else slice(y0, y1)
        for c in range(nch):
            np.multiply(block[c], factor, out=peak)
            np.rint(peak, out=peak)
            np.clip(peak, 0, 255, out=peak)
            image[rows, :, c] = peak

    strips = [(y0, min(y0 + DISPLAY_STRIP_ROWS, h)) for y0 in range(0, h, DISPLAY_STRIP_ROWS)]
    if clamp:
        clamp_planar(planar, threads)
    sample = (planar_max_sample if drive == "max" else planar_luminance_sample)(planar, footprint)
    black, white = asinh_limits(sample, white_percentile, black_percentile)
    run_strips(stretch, strips, threads)
    return image


def clamp_planar(planar: np.ndarray, threads: int | None = None) -> np.ndarray:
    """In place: NaN → 0 and negative → 0, without full-size temporaries."""
    def clamp(y0, y1):
        for c in range(planar.shape[0]):
            np.fmax(planar[c, y0:y1], 0.0, out=planar[c, y0:y1])

    h = planar.shape[1]
    run_strips(clamp, [(y0, min(y0 + DISPLAY_STRIP_ROWS, h)) for y0 in range(0, h, DISPLAY_STRIP_ROWS)], threads)
    return planar


def run_strips(fn, strips, threads: int | None) -> None:
    """Call ``fn(y0, y1)`` for each strip, on ``threads`` threads (default: up to 8)."""
    threads = threads or min(8, os.cpu_count() or 1)
    if threads <= 1 or len(strips) <= 1:
        for y0, y1 in strips:
            fn(y0, y1)
        return
    with ThreadPoolExecutor(max_workers=threads) as pool:
        for f in [pool.submit(fn, y0, y1) for y0, y1 in strips]:
            f.result()
