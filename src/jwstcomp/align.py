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


def _bbox(shape: tuple[int, int], wcs: WCS, grid: MosaicGrid) -> tuple[slice, slice]:
    """Mosaic pixel box covering an input image (edges sampled, small margin)."""
    ny, nx = shape
    t = np.linspace(0, 1, 64)
    xs = np.concatenate([t * (nx - 1), np.full(64, nx - 1), t * (nx - 1), np.zeros(64)])
    ys = np.concatenate([np.zeros(64), t * (ny - 1), np.full(64, ny - 1), t * (ny - 1)])
    mx, my = grid.wcs.world_to_pixel(wcs.pixel_to_world(xs, ys))
    gy, gx = grid.shape
    x0 = int(np.clip(np.floor(np.nanmin(mx)) - 2, 0, gx))
    x1 = int(np.clip(np.ceil(np.nanmax(mx)) + 3, 0, gx))
    y0 = int(np.clip(np.floor(np.nanmin(my)) - 2, 0, gy))
    y1 = int(np.clip(np.ceil(np.nanmax(my)) + 3, 0, gy))
    return slice(y0, y1), slice(x0, x1)


def _reproject_into(data, wcs, grid: MosaicGrid, box, order: str):
    """Reproject only into ``box`` of the mosaic; returns (values, footprint) for the box."""
    sub_wcs = grid.wcs.slice(box)
    shape = (box[0].stop - box[0].start, box[1].stop - box[1].start)
    return reproject_interp((data, wcs), sub_wcs, shape_out=shape, order=order)


def align_exposure(e: Exposure, grid: MosaicGrid, clip: tuple[float, float]) -> AlignedLayer:
    data, wcs = fitsio.read_data(e.path)
    fill_holes(data, clip[1])  # saturated cores → brightest value → 1 after scaling
    box = _bbox(data.shape, wcs, grid)
    values, footprint = _reproject_into(data, wcs, grid, box, "bilinear")
    del data
    values = clip_scale(values.astype(np.float32), *clip)
    values[footprint <= 0] = np.nan
    full = np.full(grid.shape, np.nan, dtype=np.float32)
    full[box] = values
    del values, footprint

    mask = None
    if e.segm_path is not None:
        labels, lwcs = fitsio.read_data(e.segm_path)
        lbox = _bbox(labels.shape, lwcs, grid)
        rl, rfp = _reproject_into(labels, lwcs, grid, lbox, "nearest-neighbor")
        del labels
        # feather inside a padded box only; the rest of the mosaic is empty
        pad = int(4 * FEATHER_PIXELS) + 1
        gy, gx = grid.shape
        py = slice(max(lbox[0].start - pad, 0), min(lbox[0].stop + pad, gy))
        px = slice(max(lbox[1].start - pad, 0), min(lbox[1].stop + pad, gx))
        local = np.zeros((py.stop - py.start, px.stop - px.start), dtype=bool)
        iy, ix = lbox[0].start - py.start, lbox[1].start - px.start
        local[iy : iy + rl.shape[0], ix : ix + rl.shape[1]] = masks.binary_mask(np.where(rfp > 0, rl, 0))
        mask = np.zeros(grid.shape, dtype=np.uint8)
        mask[py, px] = masks.feather(local, FEATHER_PIXELS)
    return AlignedLayer(e.stem, e.filter, full, mask, grid.wcs, clip, grid.fingerprint)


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
