"""Colour steps of the background and composite, on linear planar (3, H, W) images.

Background (specs/003-colour-balance/research.md R1–R2): the NIRCam sum is white-balanced so
typical emission is neutral (``balance_factors``), then its chroma is raised by ``saturation``,
falling back to 1 towards the highlights so bright cores stay neutral (``saturate``).

Composite (R3–R4): MIRI emission above its own sky (``emission``) is added to the background
in warm colours; the result keeps the background's brightness and takes the colour of the sum:

    out = (B + M) · L_B / L_(B+M)        (L = channel mean)

so ``mean_c(out) = L_B`` everywhere (Constitution Principles I–II).
"""

from __future__ import annotations

import numpy as np
from astropy.stats import sigma_clipped_stats

from scipy import ndimage

from jwstcomp.stretch import block_reduce, percentile_or, run_strips, sample_positive

STRIP_ROWS = 512
BALANCE_PERCENTILE = 95.0  # each channel's level here is made equal
HIGHLIGHT_FADE = (0.3, 1.0)  # saturation falls back to 1 as luminance (white = 1) rises lo → hi
FADE_COMPRESSION = 0.5  # the composite's core fade sees highlight compression to this power
SKY_CLIP_SIGMA = 2.5
EMISSION_RAMP = (0.5, 1.5)  # MIRI colour: none below 0.5×, full above 1.5× the threshold
MIRI_MATCH_PERCENTILE = 95.0  # MIRI brightness is matched to the background's at this level


def _strips(h: int) -> list[tuple[int, int]]:
    return [(y0, min(y0 + STRIP_ROWS, h)) for y0 in range(0, h, STRIP_ROWS)]


def smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def balance_factors(planar: np.ndarray, footprint: np.ndarray | None,
                    percentile: float = BALANCE_PERCENTILE) -> tuple[float, float, float]:
    """Per-channel factors that make the channels' ``percentile`` levels equal (their mean
    is kept). A channel without data gets 1."""
    refs = [float(percentile_or(sample_positive(planar[c], footprint), percentile, 0.0))
            for c in range(3)]
    good = [r for r in refs if r > 0]
    if not good:
        return (1.0, 1.0, 1.0)
    mean = float(np.mean(good))
    return tuple(mean / r if r > 0 else 1.0 for r in refs)


def scale_channels(planar: np.ndarray, factors, threads: int | None = None) -> np.ndarray:
    def rows(y0, y1):
        for c in range(3):
            planar[c, y0:y1] *= np.float32(factors[c])

    run_strips(rows, _strips(planar.shape[1]), threads)
    return planar


def saturate(planar: np.ndarray, k: float, fade: tuple[float, float] | None = HIGHLIGHT_FADE,
             threads: int | None = None) -> np.ndarray:
    """In place: move each pixel's channels away from (k > 1) or towards (k < 1) their mean,
    keeping the mean and hue. With ``fade``, the factor returns to 1 as the mean rises from
    fade[0] to fade[1] (white = 1), so highlights are not tinted. Where the full factor would
    push a channel below 0, the factor is reduced to just reach 0 (no clipping)."""
    if k == 1.0:
        return planar

    def rows(y0, y1):
        block = planar[:, y0:y1]
        lum = block.mean(axis=0, dtype=np.float32)
        if fade is None:
            kk = np.float32(k)
        else:
            kk = 1.0 + (k - 1.0) * (1.0 - smoothstep((lum - fade[0]) / (fade[1] - fade[0])))
            kk = kk.astype(np.float32)
        if k > 1.0:
            low = block.min(axis=0)
            room = np.full_like(lum, np.inf)
            np.divide(lum, lum - low, out=room, where=lum > low)
            kk = np.minimum(kk, room)
        for c in range(3):
            ch = block[c]
            ch -= lum
            ch *= kk
            ch += lum
            np.maximum(ch, 0.0, out=ch)  # rounding only

    run_strips(rows, _strips(planar.shape[1]), threads)
    return planar


def sky_level(values: np.ndarray) -> tuple[float, float]:
    """(sky, noise) of a layer: sigma-clipped median and standard deviation of a sample."""
    sample = values[np.isfinite(values)]
    if sample.size == 0:
        return 0.0, 0.0
    _, median, std = sigma_clipped_stats(sample, sigma=SKY_CLIP_SIGMA, maxiters=10)
    return float(median), float(std)


def emission(values: np.ndarray, sky: float, noise: float, n_sigma: float,
             ramp: tuple[float, float] = EMISSION_RAMP) -> np.ndarray:
    """Signal above the sky, faded in smoothly: 0 below sky + ramp[0]·n·noise, the full
    excess above sky + ramp[1]·n·noise. NaN → 0."""
    excess = np.nan_to_num(np.asarray(values, dtype=np.float32) - np.float32(sky), nan=0.0)
    np.maximum(excess, 0.0, out=excess)
    width = n_sigma * noise
    if width > 0:
        excess *= smoothstep((excess - ramp[0] * width) / ((ramp[1] - ramp[0]) * width))
    return excess


def match_gain(background: np.ndarray, miri: np.ndarray, both: np.ndarray,
               percentile: float = MIRI_MATCH_PERCENTILE) -> float:
    """Factor that brings MIRI's ``percentile`` luminance to the background's, where both
    have data (1 if either is empty)."""
    def level(p):
        step = max(1, p[0].size // 2_000_000)
        lum = sum(p[c].reshape(-1)[::step] for c in range(3)) / np.float32(3)
        lum = lum[both.reshape(-1)[::step]]
        lum = lum[lum > 0]
        return float(np.percentile(lum, percentile)) if lum.size else 0.0

    lb, lm = level(background), level(miri)
    return lb / lm if lb > 0 and lm > 0 else 1.0


def overlay(background: np.ndarray, miri: np.ndarray, threads: int | None = None,
            fade: tuple[float, float] | None = None,
            compression: np.ndarray | None = None) -> np.ndarray:
    """In place: ``background`` becomes (B + M)·L_B/L_(B+M); ``miri`` is overwritten.
    Where B + M is black the background is kept. With ``fade``, the MIRI colour gives way to
    the background's own colour as L_B rises from fade[0] to fade[1] (white = 1), so bright
    cores keep the background's (neutral) colour. Luminance is L_B either way. If the
    background was highlight-compressed, pass the factor (``compression``): the fade then
    sees L_B / compression^FADE_COMPRESSION, half-way (in log) between the brightness before
    and after compression. Before (power 1) neutralises whole bulges into flat white discs;
    after (power 0) lets stellar MIRI light tint compact nuclei."""
    def rows(y0, y1):
        b = background[:, y0:y1]
        s = miri[:, y0:y1]
        lb = b.mean(axis=0, dtype=np.float32)
        s += b
        ls = s.mean(axis=0, dtype=np.float32)
        ratio = np.divide(lb, ls, out=np.zeros_like(lb), where=ls > 0)
        keep = ls <= 0
        h = None
        if fade is not None:
            lf = lb if compression is None else lb / compression[y0:y1] ** np.float32(FADE_COMPRESSION)
            h = smoothstep((lf - fade[0]) / (fade[1] - fade[0])).astype(np.float32)
            if len(fade) > 2:
                h *= np.float32(fade[2])  # share of the MIRI colour removed at full fade
        for c in range(3):
            np.multiply(s[c], ratio, out=s[c])
            s[c][keep] = b[c][keep]
            if h is not None:
                s[c] += h * (b[c] - s[c])
            b[c] = s[c]

    run_strips(rows, _strips(background.shape[1]), threads)
    return background


HIGHLIGHT_KNEE = 0.2  # large-scale luminance (white = 1) above which highlights are compressed
HIGHLIGHT_SCALE = 128.0  # Gaussian sigma (full-resolution pixels) of the "large scale"
HIGHLIGHT_POWER = 0.5  # large-scale brightness above the knee grows as (G/knee)^power
HIGHLIGHT_DETAIL_SCALES = (32.0, 8.0)  # then smaller scales, so compact cores (galaxy nuclei)
HIGHLIGHT_DETAIL_KNEE = 0.3  # do not flatten into white discs; stars (σ ≪ 8 px) stay below this


def compress_highlights(planar: np.ndarray, knee: float = HIGHLIGHT_KNEE,
                        sigma_px: float = HIGHLIGHT_SCALE, threads: int | None = None,
                        power: float = HIGHLIGHT_POWER) -> np.ndarray | None:
    """In place: lower the large-scale brightness of bright regions (galaxy cores, nebula
    cores) while keeping their fine structure, so they keep gradation instead of flattening
    at white. G = luminance blurred by ``sigma_px``; where G > knee every channel is scaled by
    knee·(G/knee)^power / G (continuous at the knee; power 0 would flatten, 1 does nothing). One factor per
    pixel for all channels: hue and saturation are unchanged. Returns the per-pixel factor
    (None if nothing was compressed)."""
    h, w = planar.shape[1:]
    lum = planar.mean(axis=0, dtype=np.float32)
    n = max(1, int(sigma_px // 8))
    if n == 1 and sigma_px >= 8:
        n = 2  # σ ≥ 4 reduced pixels is still smooth; halves the full-size temporaries
    small = block_reduce(lum, n) if n > 1 else lum
    del lum
    small = ndimage.gaussian_filter(np.nan_to_num(small, nan=0.0).astype(np.float32), sigma_px / n)
    factor_small = np.ones_like(small)
    over = small > knee
    factor_small[over] = (small[over] / knee) ** (power - 1.0)
    if not over.any():
        return None
    zoom = (h / small.shape[0], w / small.shape[1])
    factor = ndimage.zoom(factor_small, zoom, order=1, grid_mode=True, mode="nearest")[:h, :w]
    if factor.shape != (h, w):  # rounding: pad with edge values
        factor = np.pad(factor, ((0, h - factor.shape[0]), (0, w - factor.shape[1])), mode="edge")

    def rows(y0, y1):
        f = factor[y0:y1]
        for c in range(3):
            planar[c, y0:y1] *= f

    run_strips(rows, _strips(h), threads)
    return factor


LUMINANCE_MATCH_PERCENTILE = 99.0  # the luminance image is scaled to the colour image's level here


def replace_luminance(planar: np.ndarray, footprint: np.ndarray, lum: np.ndarray,
                      lum_footprint: np.ndarray, threads: int | None = None) -> np.ndarray:
    """In place: give ``planar`` the brightness of ``lum`` (a monochrome image of other
    filters) and keep its own colour. ``lum`` is first scaled so its 99th percentile equals
    that of ``planar``'s luminance where both have data. Pixels without colour (black) take
    ``lum`` as neutral grey; pixels outside ``lum_footprint`` are unchanged."""
    both = footprint & lum_footprint
    step = max(1, both.size // 2_000_000)
    sel = both.reshape(-1)[::step]
    own = sum(planar[c].reshape(-1)[::step] for c in range(3))[sel] / np.float32(3)
    mono = lum.reshape(-1)[::step][sel]
    own, mono = own[own > 0], mono[mono > 0]
    if own.size == 0 or mono.size == 0:
        return planar
    gain = np.float32(np.percentile(own, LUMINANCE_MATCH_PERCENTILE)
                      / np.percentile(mono, LUMINANCE_MATCH_PERCENTILE))

    def rows(y0, y1):
        b = planar[:, y0:y1]
        target = np.maximum(lum[y0:y1], 0) * gain
        lb = b.mean(axis=0, dtype=np.float32)
        ok = lum_footprint[y0:y1]
        ratio = np.divide(target, lb, out=np.ones_like(lb), where=(lb > 0) & ok)
        grey = ok & (lb <= 0)
        for c in range(3):
            b[c] *= ratio
            b[c][grey] = target[grey]

    run_strips(rows, _strips(planar.shape[1]), threads)
    return planar


def compress_highlights_multiscale(planar: np.ndarray, scale: float = 1.0, threads: int | None = None,
                                   power: float = HIGHLIGHT_POWER) -> np.ndarray | None:
    """``compress_highlights`` at HIGHLIGHT_SCALE (knee HIGHLIGHT_KNEE), then at each of
    HIGHLIGHT_DETAIL_SCALES (knee HIGHLIGHT_DETAIL_KNEE); sigmas are multiplied by ``scale``
    (1 / preview factor). Returns the combined per-pixel factor, or None."""
    total = None
    passes = [(HIGHLIGHT_SCALE, HIGHLIGHT_KNEE)] + [(s, HIGHLIGHT_DETAIL_KNEE) for s in HIGHLIGHT_DETAIL_SCALES]
    for sigma, knee in passes:
        f = compress_highlights(planar, knee=knee, sigma_px=sigma * scale, threads=threads, power=power)
        if f is not None:
            total = f if total is None else np.multiply(total, f, out=total)
    return total


PLATEAU_MIN = 0.9  # filled saturated holes are ≥ 1 (the align clip high) before merge offsets
PLATEAU_TOLERANCE = 1e-4  # relative 3×3 range below which a pixel counts as flat
PLATEAU_MIN_AREA = 4  # full-resolution pixels; smaller flat patches are ignored
PLATEAU_FEATHER = 3.0  # full-resolution pixels over which the neutral zone fades out
PLATEAU_REACH = 2.0  # the neutral zone fades out smoothly over this many equivalent radii


def flat_plateau(data: np.ndarray) -> np.ndarray:
    """Pixels of a merged layer inside a saturated-hole plateau: align fills each saturated
    hole with one constant, so its interior is exactly flat and bright; real emission never is."""
    d = np.nan_to_num(data, nan=0.0)
    spread = ndimage.maximum_filter(d, 3)
    spread -= ndimage.minimum_filter(d, 3)
    return (spread <= PLATEAU_TOLERANCE * np.abs(d)) & (d >= PLATEAU_MIN)


def neutralise_plateaus(planar: np.ndarray, plateaus: np.ndarray, scale: float = 1.0) -> int:
    """In place: give saturated cores neutral colour. Filters saturate over different radii, so
    a saturated star or nucleus gets a coloured dot and ring (one filter's flat fill against
    another's real peak). Around each plateau region the colour is moved towards its
    luminance (channel mean), fully at the plateau and fading smoothly to none at
    PLATEAU_REACH equivalent radii + 2 × PLATEAU_FEATHER px (× ``scale`` = 1 / preview factor),
    so large saturated stars get no hard-edged disc. Brightness is kept. Returns the number
    of regions."""
    labels, n = ndimage.label(plateaus)
    if n == 0:
        return 0
    h, w = plateaus.shape
    feather = max(PLATEAU_FEATHER * scale, 1.0)
    min_area = max(1.0, PLATEAU_MIN_AREA * scale * scale)
    weight = None
    done = 0
    for k, box in enumerate(ndimage.find_objects(labels), start=1):
        if box is None:
            continue
        region = labels[box] == k
        area = float(region.sum())
        if area < min_area:
            continue
        grow = max(np.sqrt(area / np.pi), 2.0 * scale)
        pad = int(np.ceil(PLATEAU_REACH * grow + 2 * feather)) + 1
        big = (slice(max(box[0].start - pad, 0), min(box[0].stop + pad, h)),
               slice(max(box[1].start - pad, 0), min(box[1].stop + pad, w)))
        mask = labels[big] == k
        dist = ndimage.distance_transform_edt(~mask)
        wk = (1.0 - smoothstep(dist / (PLATEAU_REACH * grow + 2 * feather))).astype(np.float32)
        b = planar[:, big[0], big[1]]
        lum = b.mean(axis=0)
        for c in range(planar.shape[0]):
            b[c] += wk * (lum - b[c])
        done += 1
    return done
