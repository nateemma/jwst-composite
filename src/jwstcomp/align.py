"""Reproject every exposure of a target onto one shared mosaic grid.

Output: ``<target>/aligned/<stem>.fits`` per exposure, linear 0–1 float32 data plus a binary
(feathered) segmentation mask. See research.md R3–R6.
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import astropy.units as u
import numpy as np
from astropy.wcs import WCS
from astropy.wcs.utils import proj_plane_pixel_scales
from reproject import reproject_interp
from reproject.mosaicking import find_optimal_celestial_wcs
from scipy import ndimage

from jwstcomp import fitsio, layers, masks
from jwstcomp.fitsio import Exposure
from jwstcomp.layers import AlignedLayer
from jwstcomp.stretch import clip_scale

log = logging.getLogger(__name__)

CLIP_PERCENTILES = (0.5, 99.5)
FEATHER_PIXELS = 2.0
# Enclosed NaN regions up to this many mosaic pixels are saturated cores (filled white);
# larger ones are coverage gaps (left empty).
MAX_HOLE_PIXELS = 10_000
_STATS_SAMPLE = 4_000_000


@dataclass(frozen=True)
class MosaicGrid:
    wcs: WCS
    shape: tuple[int, int]
    fingerprint: str


def compute_fingerprint(exposures: list[Exposure]) -> str:
    """Identify the inputs and options that determine the aligned output."""
    h = hashlib.sha256()
    h.update(f"format={layers.FORMAT_VERSION};feather={FEATHER_PIXELS};"
             f"clip={CLIP_PERCENTILES};holes={MAX_HOLE_PIXELS}".encode())
    for e in exposures:
        for p in (e.path, e.segm_path):
            if p is not None:
                st = p.stat()
                h.update(f"{p.name}:{st.st_size}:{int(st.st_mtime)};".encode())
    return h.hexdigest()


def is_up_to_date(target: Path, exposures: list[Exposure], fingerprint: str) -> bool:
    for e in exposures:
        path = layers.aligned_path(target, e.stem)
        if not path.exists():
            return False
        if layers.read_layer_header(path).get("FINGERPR") != fingerprint:
            return False
    return True


def _sample(data: np.ndarray) -> np.ndarray:
    finite = data[np.isfinite(data)]
    if finite.size > _STATS_SAMPLE:
        finite = finite[:: finite.size // _STATS_SAMPLE + 1]
    return finite


def clip_limits(exposures: list[Exposure]) -> dict[str, tuple[float, float]]:
    """Per-filter (lo, hi): widest 0.5/99.5 percentile range over that filter's exposures."""
    limits: dict[str, tuple[float, float]] = {}
    for e in exposures:
        data, _ = fitsio.read_data(e.path)
        sample = _sample(data)
        if sample.size == 0:
            log.warning("%s has no finite pixels", e.path.name)
            continue
        lo, hi = (float(v) for v in np.percentile(sample, CLIP_PERCENTILES))
        if e.filter.name in limits:
            plo, phi = limits[e.filter.name]
            lo, hi = min(lo, plo), max(hi, phi)
        if hi <= lo:
            hi = lo + 1.0
        limits[e.filter.name] = (lo, hi)
        log.debug("%s: clip %.4g – %.4g", e.stem, lo, hi)
    return limits


def mosaic_grid(exposures: list[Exposure], fingerprint: str) -> MosaicGrid:
    inputs = [fitsio.read_wcs(e.path) for e in exposures]
    scale = min(float(np.min(proj_plane_pixel_scales(w))) for _, w in inputs) * u.deg
    wcs, shape = find_optimal_celestial_wcs(inputs, resolution=scale)
    return MosaicGrid(wcs, (int(shape[0]), int(shape[1])), fingerprint)


def fill_holes(data: np.ndarray, value: float) -> np.ndarray:
    """Set enclosed NaN regions (not touching the array border, at most MAX_HOLE_PIXELS)
    to ``value``. These are saturated star cores; border-connected NaN is outside the
    coverage and stays NaN. Works in the source image frame, in place."""
    nan = ~np.isfinite(data)
    if not nan.any():
        return data
    labels, n = ndimage.label(nan)
    sizes = np.bincount(labels.ravel(), minlength=n + 1)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    fill = sizes <= MAX_HOLE_PIXELS
    fill[0] = False
    fill[border] = False
    if fill.any():
        data[fill[labels]] = value
    return data


def align_exposure(e: Exposure, grid: MosaicGrid, clip: tuple[float, float]) -> AlignedLayer:
    data, wcs = fitsio.read_data(e.path)
    fill_holes(data, clip[1])  # saturated cores → brightest value → 1 after scaling
    reproj, footprint = reproject_interp((data, wcs), grid.wcs, shape_out=grid.shape)
    del data
    reproj = clip_scale(reproj.astype(np.float32), *clip)
    reproj[footprint <= 0] = np.nan

    mask = None
    if e.segm_path is not None:
        labels, lwcs = fitsio.read_data(e.segm_path)
        rl, rfp = reproject_interp(
            (labels, lwcs), grid.wcs, shape_out=grid.shape, order="nearest-neighbor"
        )
        mask = masks.feather(masks.binary_mask(np.where(rfp > 0, rl, 0)), FEATHER_PIXELS)
    return AlignedLayer(e.stem, e.filter, reproj, mask, grid.wcs, clip, grid.fingerprint)


def align_target(target: Path, force: bool = False) -> str:
    """Align all exposures in ``target``. Returns a short status string."""
    target = Path(target)
    exposures = fitsio.find_exposures(target)
    if not exposures:
        return "skipped (no *_i2d.fits files)"
    fingerprint = compute_fingerprint(exposures)
    if not force and is_up_to_date(target, exposures, fingerprint):
        return "up-to-date"

    t0 = time.monotonic()
    log.info("Computing clip limits for %d exposures", len(exposures))
    limits = clip_limits(exposures)
    grid = mosaic_grid(exposures, fingerprint)
    log.info("Mosaic grid %d × %d", grid.shape[1], grid.shape[0])
    for i, e in enumerate(exposures, 1):
        if e.filter.name not in limits:
            continue
        log.info("(%d/%d) Reprojecting %s [%s]", i, len(exposures), e.stem, e.filter.name)
        layer = align_exposure(e, grid, limits[e.filter.name])
        layers.write_layer(layers.aligned_path(target, e.stem), layer)
    return f"ran ({len(exposures)} layers, {time.monotonic() - t0:.0f} s)"
