"""Shared fixtures: a tiny synthetic target that looks like MAST Level-3 products."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS

RA0, DEC0 = 24.174, 15.783  # arbitrary sky position

# (file stem, instrument, FILTER, PUPIL, size, pixel scale arcsec, offset arcsec)
SYNTHETIC_EXPOSURES = [
    ("jw09999-o001_t001_nircam_clear-f200w", "NIRCAM", "F200W", "CLEAR", 64, 0.20, (0.0, 0.0)),
    ("jw09999-o001_t001_nircam_clear-f444w", "NIRCAM", "F444W", "CLEAR", 48, 0.27, (0.6, -0.4)),
    ("jw09999-o002_t001_miri_f1130w", "MIRI", "F1130W", None, 32, 0.40, (-0.5, 0.5)),
    # a second, overlapping tile of the same MIRI filter (merged with the first)
    ("jw09999-o003_t002_miri_f1130w", "MIRI", "F1130W", None, 32, 0.40, (2.5, 1.5)),
]

# Sources in sky offsets (arcsec) from the centre: (dx, dy, sigma_arcsec, peak)
SOURCES = [(-3.0, -2.0, 0.6, 50.0), (2.5, 3.0, 0.8, 30.0), (0.0, 0.0, 1.5, 12.0), (3.5, -3.5, 0.5, 80.0)]


def make_wcs(size: int, scale_arcsec: float, offset: tuple[float, float]) -> WCS:
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [RA0 + offset[0] / 3600.0, DEC0 + offset[1] / 3600.0]
    w.wcs.crpix = [(size + 1) / 2.0, (size + 1) / 2.0]
    w.wcs.cdelt = [-scale_arcsec / 3600.0, scale_arcsec / 3600.0]
    return w


def render(size: int, wcs: WCS, rng: np.random.Generator) -> np.ndarray:
    """Image of the synthetic sources on a sky of 1.0 with a little noise."""
    yy, xx = np.mgrid[0:size, 0:size]
    ra, dec = wcs.wcs_pix2world(xx, yy, 0)
    dx = (ra - RA0) * 3600.0 * np.cos(np.radians(DEC0))
    dy = (dec - DEC0) * 3600.0
    image = rng.normal(1.0, 0.05, (size, size))
    for sx, sy, sig, peak in SOURCES:
        r2 = (dx - sx) ** 2 + (dy - sy) ** 2
        image += peak * np.exp(-r2 / (2 * sig**2))
    return image.astype(np.float32)


def write_exposure(directory: Path, stem, instrument, filt, pupil, size, scale, offset, rng, hole=False):
    wcs = make_wcs(size, scale, offset)
    image = render(size, wcs, rng)
    if hole:
        c = size // 2
        y, x = np.mgrid[0:size, 0:size]
        image += (40.0 * image.max() * np.exp(-((y - c) ** 2 + (x - c - 8) ** 2) / (2 * 2.5**2))).astype(np.float32)
        image[c - 2 : c + 3, c + 6 : c + 11] = np.nan  # saturated core of a bright star
    primary = fits.PrimaryHDU()
    primary.header["INSTRUME"] = instrument
    primary.header["FILTER"] = filt
    primary.header["EFFEXPTM"] = 1000.0
    if pupil:
        primary.header["PUPIL"] = pupil
    sci = fits.ImageHDU(image, header=wcs.to_header(), name="SCI")
    fits.HDUList([primary, sci]).writeto(directory / f"{stem}_i2d.fits")


@pytest.fixture
def synthetic_target(tmp_path: Path) -> Path:
    """A target directory with small overlapping exposures: two NIRCam filters and two
    tiles of one MIRI filter."""
    target = tmp_path / "SYNTH"
    target.mkdir()
    rng = np.random.default_rng(42)
    for i, (stem, inst, filt, pupil, size, scale, offset) in enumerate(SYNTHETIC_EXPOSURES):
        write_exposure(target, stem, inst, filt, pupil, size, scale, offset, rng, hole=(i == 0))
    return target
