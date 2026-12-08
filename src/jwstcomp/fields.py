"""Which pixels of a resampled exposure saw the sky.

MIRI full-frame images include the coronagraph windows on the left of the detector
(columns < 360). Some pipeline versions resample them into the ``_i2d`` mosaic, where they
appear as bright striped blocks next to the imager field, and the segmentation map labels
them as sources. The imager's illuminated field (SIAF aperture ``MIRIM_ILLUM``) is projected
onto the mosaic for every pointing in the file's HDRTAB; pixels outside all of them are not
sky.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

log = logging.getLogger(__name__)

MIRI_FIELD_APERTURE = "MIRIM_ILLUM"
# apertures whose data lies inside the imager field; coronagraph / target-acquisition
# observations are left alone
IMAGER_APERTURE_PREFIXES = ("MIRIM_FULL", "MIRIM_ILLUM", "MIRIM_BRIGHTSKY", "MIRIM_SUB",
                            "MIRIM_SLITLESS")
POINTING_COLUMNS = ("V2_REF", "V3_REF", "RA_REF", "DEC_REF", "ROLL_REF")


@lru_cache(maxsize=1)
def _miri_field_aperture():
    import pysiaf

    return pysiaf.Siaf("MIRI")[MIRI_FIELD_APERTURE]


def inside_convex(xx: np.ndarray, yy: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """True for points (xx, yy) inside the convex polygon ``poly`` (N × 2, either winding)."""
    pos = np.ones(np.shape(xx), bool)
    neg = np.ones(np.shape(xx), bool)
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        c = (x1 - x0) * (yy - y0) - (y1 - y0) * (xx - x0)
        pos &= c >= 0
        neg &= c <= 0
    return pos | neg


def fill_polygon(out: np.ndarray, poly: np.ndarray) -> None:
    """Set pixels of ``out`` (bool, H × W) whose centres lie inside ``poly`` (pixel x, y)."""
    h, w = out.shape
    x0 = max(int(np.floor(poly[:, 0].min())), 0)
    x1 = min(int(np.ceil(poly[:, 0].max())) + 1, w)
    y0 = max(int(np.floor(poly[:, 1].min())), 0)
    y1 = min(int(np.ceil(poly[:, 1].max())) + 1, h)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    out[y0:y1, x0:x1] |= inside_convex(xx, yy, poly)


def _pointings(path: Path) -> list[tuple[float, ...]] | None:
    """Distinct (V2_REF, V3_REF, RA_REF, DEC_REF, ROLL_REF) of the inputs to a MIRI imager
    mosaic, or None when the file is not one (or lacks the table)."""
    with fits.open(path, memmap=False) as hdul:
        if str(hdul[0].header.get("INSTRUME", "")).upper() != "MIRI":
            return None
        if "HDRTAB" not in hdul:
            return None
        table = hdul["HDRTAB"].data
        names = table.columns.names
        if not all(c in names for c in POINTING_COLUMNS):
            return None
        if "APERNAME" in names:
            apertures = {str(a).strip().upper() for a in table["APERNAME"]}
            if not all(a.startswith(IMAGER_APERTURE_PREFIXES) for a in apertures):
                return None
        rows = {tuple(float(r[c]) for c in POINTING_COLUMNS) for r in table}
    return sorted(rows)


def imager_field(path: Path, shape: tuple[int, int], wcs: WCS) -> np.ndarray | None:
    """Bool image (``shape``, on ``wcs``) of pixels inside the illuminated imager field of
    at least one input pointing, or None when this does not apply (not MIRI imaging, or no
    pointing table)."""
    pointings = _pointings(Path(path))
    if not pointings:
        return None
    from pysiaf.utils import rotations

    ap = _miri_field_aperture()
    field = np.zeros(shape, bool)
    for v2, v3, ra, dec, roll in pointings:
        ap.set_attitude_matrix(rotations.attitude(v2, v3, ra, dec, roll))
        cra, cdec = ap.corners("sky")
        x, y = wcs.world_to_pixel_values(cra, cdec)
        fill_polygon(field, np.c_[x, y])
    return field
