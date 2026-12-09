"""Reproject every exposure of a target onto one shared mosaic grid.

Output: ``<target>/aligned/<stem>.fits`` per exposure, linear 0–1 float32 data. See
specs/001-pipeline-rework/research.md R3–R6; segmentation masks were dropped in 002.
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

from jwstcomp import fields, fitsio, layers, resources
from jwstcomp.fitsio import Exposure
from jwstcomp.layers import AlignedLayer
from jwstcomp.stretch import clip_scale

log = logging.getLogger(__name__)

CLIP_PERCENTILES = (0.5, 99.5)  # → 0 and 1; values above 1 are kept (galaxy and star cores)
# Enclosed NaN regions up to this many mosaic pixels are saturated cores (filled white);
# larger ones are coverage gaps (left empty).
MAX_HOLE_PIXELS = 10_000
MAX_BAD_PIXELS = 50  # larger sky-rimmed holes are masked regions and stay NaN
RIM_NOISE_SIGMAS = 5.0  # a saturated core's rim median exceeds its surroundings by this much
_STATS_SAMPLE = 4_000_000
# Part of the output: changing any of these makes existing aligned files out of date.


@dataclass(frozen=True)
class MosaicGrid:
    wcs: WCS
    shape: tuple[int, int]
    fingerprint: str


def compute_fingerprint(exposures: list[Exposure]) -> str:
    """Identify the inputs and options that determine the aligned output."""
    h = hashlib.sha256()
    h.update(f"format={layers.FORMAT_VERSION};clip={CLIP_PERCENTILES};high=open;holes={MAX_HOLE_PIXELS},rim{RIM_NOISE_SIGMAS:g},bad{MAX_BAD_PIXELS};"
             f"roundtrip=0;field={fields.MIRI_FIELD_APERTURE}".encode())
    for e in exposures:
        st = e.path.stat()
        h.update(f"{e.path.name}:{st.st_size}:{int(st.st_mtime)};".encode())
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
        data, wcs = fitsio.read_data(e.path)
        field = fields.imager_field(e.path, data.shape, wcs)
        if field is not None:
            data[~field] = np.nan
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


def _saturated_rim(data: np.ndarray, hole: np.ndarray, valid: np.ndarray) -> tuple[bool, float, float]:
    """(whether the hole looks like a saturated core, the brightest and the median rim value). A saturated
    core sits at the top of a steep profile, so its rim is far brighter than the ring at one
    to two hole radii; a masked or bad detector region's rim looks like its surroundings."""
    dist = ndimage.distance_transform_edt(~hole)
    rim = (dist <= 1.5) & valid
    if not rim.any():
        return False, 0.0, float("nan")
    rim_vals = data[rim]
    rim_med = float(np.median(rim_vals))
    radius = max(np.sqrt(hole.sum() / np.pi), 2.0)
    ring = (dist > radius) & (dist <= 2 * radius + 2) & valid
    if ring.sum() < 8:
        return True, float(rim_vals.max()), rim_med  # no surroundings to compare with: as before
    ring_vals = data[ring]
    ring_med = float(np.median(ring_vals))
    ring_mad = float(np.median(np.abs(ring_vals - ring_med)))
    bright = rim_med > ring_med + max(abs(ring_med), RIM_NOISE_SIGMAS * 1.4826 * ring_mad)
    return bright, float(rim_vals.max()), rim_med


def fill_holes(data: np.ndarray, value: float) -> np.ndarray:
    """Set enclosed NaN regions (not touching the array border, at most MAX_HOLE_PIXELS)
    whose rim is much brighter than their surroundings to the brightest value on their rim,
    or at least ``value``. These are saturated star and galaxy cores. Small holes with a
    sky-like rim (bad pixels, at most MAX_BAD_PIXELS) get their rim's median; larger ones
    (masked detector regions) and border-connected NaN (outside the coverage) stay NaN.
    Works in the source image frame, in place."""
    nan = ~np.isfinite(data)
    if not nan.any():
        return data
    labels, n = ndimage.label(nan)
    sizes = np.bincount(labels.ravel(), minlength=n + 1)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    fill = sizes <= MAX_HOLE_PIXELS
    fill[0] = False
    fill[border] = False
    for k, box in enumerate(ndimage.find_objects(labels), start=1):
        if box is None or not fill[k]:
            continue
        radius = max(np.sqrt(sizes[k] / np.pi), 2.0)
        pad = int(np.ceil(2 * radius + 3))
        box = tuple(slice(max(b.start - pad, 0), b.stop + pad) for b in box)
        hole = labels[box] == k
        saturated, rim_max, rim_med = _saturated_rim(data[box], hole, ~nan[box])
        if saturated:
            data[box][hole] = max(rim_max, value)
        elif sizes[k] <= MAX_BAD_PIXELS and np.isfinite(rim_med):
            data[box][hole] = rim_med  # bad pixels: in-paint from the surroundings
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


STRIP_ROWS = 1024  # reproject this many mosaic rows at a time (bounds temporary memory)


def _pad(box: tuple[slice, slice], pad: int, shape: tuple[int, int]) -> tuple[slice, slice]:
    return (slice(max(box[0].start - pad, 0), min(box[0].stop + pad, shape[0])),
            slice(max(box[1].start - pad, 0), min(box[1].stop + pad, shape[1])))


def _reproject_strips(data, wcs, grid: MosaicGrid, box, order: str) -> tuple[np.ndarray, np.ndarray]:
    """Reproject onto ``box`` of the mosaic, STRIP_ROWS rows at a time, into float32.

    Returns (values, footprint>0) for the box. ``roundtrip_coords`` is off: it guards
    against projections that are not invertible across the sky, which does not happen
    for the small tangent-plane fields here (checked identical on NGC628).
    """
    ny, nx = box[0].stop - box[0].start, box[1].stop - box[1].start
    values = np.full((ny, nx), np.nan, dtype=np.float32)
    footprint = np.zeros((ny, nx), dtype=np.float32)
    for y0 in range(0, ny, STRIP_ROWS):
        y1 = min(y0 + STRIP_ROWS, ny)
        strip = (slice(box[0].start + y0, box[0].start + y1), box[1])
        reproject_interp(
            (data, wcs), grid.wcs.slice(strip), shape_out=(y1 - y0, nx), order=order,
            output_array=values[y0:y1], output_footprint=footprint[y0:y1],
            roundtrip_coords=False,
        )
    return values, footprint > 0


def align_exposure(e: Exposure, grid: MosaicGrid, clip: tuple[float, float]) -> AlignedLayer:
    """Reproject one exposure onto the part of the mosaic it covers. Memory scales with that
    area, not with the whole mosaic."""
    data, wcs = fitsio.read_data(e.path)
    fill_holes(data, clip[1])  # saturated cores → at least the 99.5th percentile (1 after scaling)
    field = fields.imager_field(e.path, data.shape, wcs)
    if field is not None:  # MIRI: drop coronagraph windows (not sky)
        data[~field] = np.nan
    box = _pad(_bbox(data.shape, wcs, grid), 2, grid.shape)

    values, covered = _reproject_strips(data, wcs, grid, box, "bilinear")
    del data
    values = clip_scale(values, *clip, clip_high=False)
    values[~covered] = np.nan
    del covered
    return AlignedLayer(e.stem, e.filter, values, grid.wcs.slice(box), clip, grid.fingerprint,
                        origin=(box[0].start, box[1].start), grid_shape=grid.shape)


def _align_and_write(target: Path, e: Exposure, grid: MosaicGrid, clip: tuple[float, float]) -> str:
    """Worker: align one exposure and write its layer file."""
    import warnings

    from astropy.wcs import FITSFixedWarning

    warnings.filterwarnings("ignore", category=FITSFixedWarning)
    t0 = time.monotonic()
    layers.write_layer(layers.aligned_path(target, e.stem), align_exposure(e, grid, clip))
    return f"{e.stem} [{e.filter.name}] {time.monotonic() - t0:.0f} s"


def memory_estimate(e: Exposure, grid: MosaicGrid) -> int:
    """Rough peak bytes for aligning ``e``: the source in memory, the cutout (values,
    footprint, compression) and one strip of reprojection temporaries (float64 coordinates)."""
    (sy, sx), wcs = fitsio.read_wcs(e.path)
    box = _bbox((sy, sx), wcs, grid)
    cut = (box[0].stop - box[0].start) * (box[1].stop - box[1].start)
    strip = STRIP_ROWS * (box[1].stop - box[1].start)
    return sy * sx * 4 * 2 + cut * 16 + strip * 8 * 12 + 300_000_000


def align_target(target: Path, force: bool = False, jobs: int | None = None) -> str:
    """Align all exposures in ``target``. Returns a short status string.

    ``jobs`` exposures are processed at once in separate processes; by default as many as
    CPU cores and memory allow (see ``resources.auto_jobs``).
    """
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
    todo = [e for e in exposures if e.filter.name in limits]
    per_job = max(memory_estimate(e, grid) for e in todo)
    n = resources.auto_jobs(len(todo), per_job, jobs)
    log.info("Aligning %d exposures, %d at a time (≈%.1f GB each)", len(todo), n, per_job / 1e9)
    if n <= 1:
        for i, e in enumerate(todo, 1):
            log.info("(%d/%d) %s", i, len(todo), _align_and_write(target, e, grid, limits[e.filter.name]))
    else:
        resources.run_parallel(
            [(_align_and_write, (target, e, grid, limits[e.filter.name])) for e in todo], n,
            lambda i, msg: log.info("(%d/%d) %s", i, len(todo), msg),
        )
    return f"ran ({len(todo)} layers, {n} at a time, {time.monotonic() - t0:.0f} s)"
