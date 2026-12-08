"""One layer per filter: the weighted average of that filter's aligned files.

Files of one filter often sit on different background levels (different programmes subtract
the sky differently), so each file is first shifted to match the files it overlaps. Then the
weights are the file's effective exposure time times a taper that falls towards the file's
edge, so overlaps are averaged (never summed) and any remaining small differences do not show
as seams. See specs/002-lrgb-tile-merge/research.md R4–R5.
"""

from __future__ import annotations

import hashlib
import logging
import time
from pathlib import Path

import numpy as np
from astropy.io import fits
from scipy import ndimage

from jwstcomp import layers, resources
from jwstcomp.fitsio import Exposure
from jwstcomp.layers import AlignedLayer
from jwstcomp.settings import FilterGroup

log = logging.getLogger(__name__)

MERGE_VERSION = 3  # 2: background matching between files; 3: separate tile groups
MERGED_DIR = "merged"
TAPER_PIXELS = 64.0  # full-resolution mosaic pixels over which a file's weight rises to full
TAPER_FLOOR = 0.02  # weight at the very edge (never 0, so a lone file still counts)
TAPER_REDUCE = 8  # distance transform on the footprint reduced by this factor
MERGE_BYTES_PER_PIXEL = 16  # numerator + denominator + taper temporaries, per union-box pixel
MIN_OVERLAP_PIXELS = 200  # overlaps smaller than this are not used to match backgrounds
OVERLAP_SAMPLE = 2_000_000  # at most this many overlap pixels per pair for the median


def merged_path(target: Path, filter_name: str, preview: int | None = None) -> Path:
    base = Path(target) / layers.ALIGNED_DIR / MERGED_DIR
    if preview and preview > 1:
        base = base / f"preview{preview}"
    return base / f"{filter_name}.fits"


def exposure_weight(i2d_path: Path) -> float:
    """Effective exposure time from the file's primary header; 1.0 if unknown."""
    try:
        value = fits.getheader(i2d_path, 0).get("EFFEXPTM")
    except OSError:
        value = None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 1.0
    return value if value > 0 else 1.0


def edge_taper(footprint: np.ndarray, taper_px: float) -> np.ndarray:
    """Per-pixel weight 0–1: TAPER_FLOOR at the footprint's edge rising linearly to 1 at
    ``taper_px`` pixels inside; 0 outside the footprint. The array border counts as edge."""
    out = np.zeros(footprint.shape, dtype=np.float32)
    if not footprint.any():
        return out
    if taper_px <= 0:
        out[footprint] = 1.0
        return out
    r = TAPER_REDUCE if taper_px >= 4 * TAPER_REDUCE else 1
    h, w = footprint.shape
    if r > 1:
        ph, pw = -(-h // r) * r, -(-w // r) * r
        padded = np.zeros((ph, pw), dtype=np.float32)
        padded[:h, :w] = footprint
        small = padded.reshape(ph // r, r, pw // r, r).mean(axis=(1, 3)) > 0.5
    else:
        small = footprint
    dist = ndimage.distance_transform_edt(np.pad(small, 1))[1:-1, 1:-1].astype(np.float32)
    if r > 1:
        dist = ndimage.zoom(dist * r, r, order=1, grid_mode=True, mode="nearest")[:h, :w]
    np.divide(dist, np.float32(taper_px), out=dist)
    np.clip(dist, TAPER_FLOOR, 1.0, out=dist)
    out[footprint] = dist[footprint]
    return out


def _overlap_difference(a: AlignedLayer, b: AlignedLayer) -> tuple[int, float] | None:
    """(overlap pixels, median of a − b over the overlap), or None if there is none."""
    y0, y1 = max(a.box[0].start, b.box[0].start), min(a.box[0].stop, b.box[0].stop)
    x0, x1 = max(a.box[1].start, b.box[1].start), min(a.box[1].stop, b.box[1].stop)
    if y1 <= y0 or x1 <= x0:
        return None
    da = a.data[y0 - a.box[0].start : y1 - a.box[0].start, x0 - a.box[1].start : x1 - a.box[1].start]
    db = b.data[y0 - b.box[0].start : y1 - b.box[0].start, x0 - b.box[1].start : x1 - b.box[1].start]
    both = np.isfinite(da) & np.isfinite(db)
    n = int(both.sum())
    if n < MIN_OVERLAP_PIXELS:
        return None
    diff = (da[both] - db[both]).astype(np.float64)
    if diff.size > OVERLAP_SAMPLE:
        diff = diff[:: diff.size // OVERLAP_SAMPLE + 1]
    return n, float(np.median(diff))


def background_offsets(tiles: list[AlignedLayer]) -> list[float]:
    """Level to subtract from each file so that overlapping files agree.

    The file with the lowest background (5th percentile) keeps its level. Files are joined
    one at a time through the largest remaining overlap with a file already matched
    (a maximum spanning tree), each shifted so the median difference in that overlap is 0.
    Files that overlap no matched file (another group of tiles elsewhere) are put on the same
    sky level: the group's lowest-background file is shifted so its 5th percentile equals the
    reference file's, and the rest of the group is matched to it through overlaps.
    """
    n = len(tiles)
    if n < 2:
        return [0.0] * n
    pairs: dict[tuple[int, int], tuple[int, float]] = {}
    for i in range(n):
        for j in range(i + 1, n):
            r = _overlap_difference(tiles[i], tiles[j])
            if r is not None:
                pairs[(i, j)] = r
    lows = []
    for t in tiles:
        v = t.data[np.isfinite(t.data)]
        lows.append(float(np.percentile(v[:: max(1, v.size // OVERLAP_SAMPLE)], 5)) if v.size else np.inf)
    ref = int(np.argmin(lows))
    offsets: list[float | None] = [None] * n
    offsets[ref] = 0.0
    while True:
        best = None
        for (i, j), (count, med) in pairs.items():
            if (offsets[i] is None) == (offsets[j] is None):
                continue  # both matched or both unmatched
            if best is None or count > best[0]:
                best = (count, i, j, med)
        if best is None:
            rest = [k for k in range(n) if offsets[k] is None]
            if not rest:
                break
            k = min(rest, key=lambda k: lows[k])  # start of a separate group of tiles
            offsets[k] = lows[k] - lows[ref] if np.isfinite(lows[k]) else 0.0
            continue
        _, i, j, med = best  # med = median(d_i − d_j)
        if offsets[i] is None:  # match i to j: d_i − s_i = d_j − s_j
            offsets[i] = med + offsets[j]
        else:
            offsets[j] = offsets[i] - med
    return [o if o is not None else 0.0 for o in offsets]


def merge_layers(tiles: list[AlignedLayer], weights: list[float], taper_px: float,
                 filter_name: str) -> AlignedLayer:
    """Weighted average of aligned files of one filter on their common grid, after matching
    their background levels."""
    if not tiles:
        raise ValueError("no files to merge")
    clip, grid = tiles[0].clip, tuple(tiles[0].grid_shape)
    for t in tiles[1:]:
        if not np.allclose(t.clip, clip, rtol=1e-6, atol=0):
            raise ValueError(f"{filter_name}: files have different brightness scaling "
                             f"({t.stem}: {t.clip} vs {tiles[0].stem}: {clip}); re-run align")
        if tuple(t.grid_shape) != grid:
            raise ValueError(f"{filter_name}: files are on different grids; re-run align")
    y0 = min(t.box[0].start for t in tiles)
    y1 = max(t.box[0].stop for t in tiles)
    x0 = min(t.box[1].start for t in tiles)
    x1 = max(t.box[1].stop for t in tiles)
    offsets = background_offsets(tiles)
    for t, off in zip(tiles, offsets):
        if off:
            log.debug("%s: %s background shifted by %+.4g", filter_name, t.stem, -off)
    num = np.zeros((y1 - y0, x1 - x0), dtype=np.float32)
    den = np.zeros_like(num)
    for t, wgt, off in zip(tiles, weights, offsets):
        fp = np.isfinite(t.data)
        taper = edge_taper(fp, taper_px)
        taper *= np.float32(wgt)
        sub = (slice(t.box[0].start - y0, t.box[0].stop - y0),
               slice(t.box[1].start - x0, t.box[1].stop - x0))
        num[sub] += np.where(fp, t.data - np.float32(off), 0.0) * taper
        den[sub] += taper
        del fp, taper
    data = np.full_like(num, np.nan)
    np.divide(num, den, out=data, where=den > 0)
    np.maximum(data, 0.0, out=data, where=np.isfinite(data))  # a shifted file may dip below 0
    del num, den
    box = (slice(y0, y1), slice(x0, x1))
    return AlignedLayer(f"merged_{filter_name}", tiles[0].filter, data,
                        tiles[0].grid_wcs.slice(box), clip, tiles[0].fingerprint,
                        origin=(y0, x0), grid_shape=grid)


def inputs_hash(stems) -> str:
    return hashlib.sha256(",".join(sorted(stems)).encode()).hexdigest()[:16]


def is_up_to_date(path: Path, input_paths: list[Path], stems) -> bool:
    path = Path(path)
    if not path.exists():
        return False
    h = layers.read_layer_header(path)
    if h.get("MERGEVER") != MERGE_VERSION or h.get("MERGEIN") != inputs_hash(stems):
        return False
    newest = max((p.stat().st_mtime_ns for p in input_paths), default=0)
    return path.stat().st_mtime_ns >= newest


def build(target: Path, group: FilterGroup, i2d_paths: dict[str, Path],
          preview: int | None = None) -> str:
    """Merge ``group``'s files and write the merged layer. Returns a status line."""
    import warnings

    from astropy.wcs import FITSFixedWarning

    warnings.filterwarnings("ignore", category=FITSFixedWarning)
    t0 = time.monotonic()
    tiles = [layers.read_layer(layers.aligned_path(target, s), preview) for s in group.stems]
    weights = [exposure_weight(i2d_paths[s]) for s in group.stems]
    taper = TAPER_PIXELS / (preview if preview and preview > 1 else 1)
    merged = merge_layers(tiles, weights, taper, group.name)
    del tiles
    layers.write_layer(merged_path(target, group.name, preview), merged, extra={
        "MERGEVER": (MERGE_VERSION, "merge rule version"),
        "MERGEIN": (inputs_hash(group.stems), "hash of the merged file stems"),
        "NTILES": (len(group.stems), "files merged"),
    })
    return f"{group.name} ({len(group.stems)} files) {time.monotonic() - t0:.0f} s"


def _union_pixels(target: Path, group: FilterGroup) -> int:
    boxes = [layers.layer_info(layers.aligned_path(target, s)).data_box for s in group.stems]
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return 0
    h = max(b[0].stop for b in boxes) - min(b[0].start for b in boxes)
    w = max(b[1].stop for b in boxes) - min(b[1].start for b in boxes)
    return h * w


def merge_target(target: Path, groups: list[FilterGroup], exposures: list[Exposure],
                 preview: int | None = None, force: bool = False, jobs: int | None = None) -> str:
    """Build every out-of-date merged layer of a target. Returns a short status string."""
    target = Path(target)
    missing = [s for g in groups for s in g.stems if not layers.aligned_path(target, s).exists()]
    if missing:
        return f"skipped (run align first: {len(missing)} layers missing)"
    i2d = {e.stem: e.path for e in exposures}
    todo = [g for g in groups if force or not is_up_to_date(
        merged_path(target, g.name, preview),
        [layers.aligned_path(target, s) for s in g.stems], g.stems)]
    if not todo:
        return "up-to-date"
    t0 = time.monotonic()
    shrink = (preview * preview) if preview and preview > 1 else 1
    per_job = max(_union_pixels(target, g) for g in todo) * MERGE_BYTES_PER_PIXEL // shrink + 200_000_000
    n = resources.auto_jobs(len(todo), per_job, jobs)
    log.info("Merging %d filters, %d at a time", len(todo), n)
    if n <= 1:
        for i, g in enumerate(todo, 1):
            log.info("(%d/%d) %s", i, len(todo), build(target, g, i2d, preview))
    else:
        resources.run_parallel([(build, (target, g, i2d, preview)) for g in todo], n,
                               lambda i, msg: log.info("(%d/%d) %s", i, len(todo), msg))
    return (f"ran ({len(todo)} of {len(groups)} filters, {n} at a time, "
            f"{time.monotonic() - t0:.0f} s)")
