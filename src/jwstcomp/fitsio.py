"""Finding and reading JWST Level-3 exposures (``*_i2d.fits`` + ``*_segm.fits``)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

from jwstcomp import filters
from jwstcomp.filters import Filter

log = logging.getLogger(__name__)

I2D_SUFFIX = "_i2d.fits"
SEGM_SUFFIX = "_segm.fits"


@dataclass(frozen=True)
class Exposure:
    path: Path
    segm_path: Path | None
    filter: Filter
    stem: str  # file name without "_i2d.fits"

    @property
    def instrument(self) -> str:
        return self.filter.instrument


def _filter_for(path: Path) -> Filter:
    try:
        header = fits.getheader(path, 0)
    except OSError as exc:  # unreadable file: fall back to the name
        log.warning("Cannot read header of %s (%s); using file name", path.name, exc)
        header = {}
    filt, pupil, inst = header.get("FILTER"), header.get("PUPIL"), header.get("INSTRUME")
    if filt or pupil:
        return filters.from_header(filt, pupil, inst)
    return filters.lookup(path.name, inst)


def find_exposures(target: Path) -> list[Exposure]:
    """All ``*_i2d.fits`` exposures in a target directory, sorted by wavelength then name."""
    target = Path(target)
    exposures = []
    for path in sorted(target.glob(f"*{I2D_SUFFIX}")):
        stem = path.name[: -len(I2D_SUFFIX)]
        segm = target / f"{stem}{SEGM_SUFFIX}"
        exposures.append(Exposure(path, segm if segm.exists() else None, _filter_for(path), stem))
    exposures.sort(key=lambda e: (e.filter.pivot_nm, e.stem))
    return exposures


def read_data(path: Path) -> tuple[np.ndarray, WCS]:
    """Read the SCI image (float32) and its celestial WCS."""
    with fits.open(path, memmap=False) as hdul:
        hdu = hdul["SCI"]
        data = np.asarray(hdu.data, dtype=np.float32)
        wcs = WCS(hdu.header).celestial
    return data, wcs


def read_wcs(path: Path) -> tuple[tuple[int, int], WCS]:
    """Shape and WCS of the SCI image without loading pixel data."""
    header = fits.getheader(path, "SCI")
    return (int(header["NAXIS2"]), int(header["NAXIS1"])), WCS(header).celestial
