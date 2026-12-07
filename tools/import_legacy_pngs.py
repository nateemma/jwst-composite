#!/usr/bin/env python
"""Turn the old pipeline's aligned greyscale PNGs into jwstcomp ``aligned/*.fits`` layers.

For quick testing of the compose stage on targets that have not been re-aligned yet.
The result is an approximation:

- the old ``*_img.png`` files are 8-bit and were stretched with asinh(x)/asinh(1); the
  stretch is inverted, but faint detail lost to 8-bit quantisation does not come back;
- the old code mirrored images left-right when the source CDELT1 > 0 (and top-bottom when
  CDELT2 < 0); that is undone here;
- old ``*_segm.png`` files stored scaled label numbers, so sources with very low label
  numbers rounded to zero; every non-zero pixel is treated as a source.

Imported layers are marked ``IMPORTED = T`` and get a fingerprint that never matches, so a
real ``jwstcomp run --steps align`` always replaces them.

    python tools/import_legacy_pngs.py TARGET [--force]
"""

from __future__ import annotations

import argparse
import logging
import sys
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import FITSFixedWarning
from PIL import Image

from jwstcomp import align, fitsio, layers, masks
from jwstcomp.layers import AlignedLayer

Image.MAX_IMAGE_PIXELS = None
LEGACY_FINGERPRINT = "imported-from-legacy-png"
log = logging.getLogger("import_legacy_pngs")


def _flips(exposure) -> tuple[bool, bool]:
    """The old adjust_orientation(): flip based on the *source* WCS CDELT."""
    _, wcs = fitsio.read_wcs(exposure.path)
    cdelt1, cdelt2 = wcs.wcs.cdelt
    return cdelt1 > 0, cdelt2 < 0


def _unflip(arr: np.ndarray, lr: bool, ud: bool) -> np.ndarray:
    if lr:
        arr = np.fliplr(arr)
    if ud:
        arr = np.flipud(arr)
    return arr


def _read_png(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """(grey value 0–1, alpha 0–1) from an old RGBA greyscale PNG."""
    rgba = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32) / 255.0
    return rgba[..., 0], rgba[..., 3]


def import_target(target: Path, force: bool = False) -> int:
    exposures = fitsio.find_exposures(target)
    if not exposures:
        log.error("%s: no *_i2d.fits files", target)
        return 0
    grid = align.mosaic_grid(exposures, LEGACY_FINGERPRINT)
    count = 0
    for e in exposures:
        out = layers.aligned_path(target, e.stem)
        if out.exists() and not force:
            log.info("%s exists; skipping", out.name)
            continue
        img = target / f"{e.stem}_img.png"
        if not img.exists():
            log.warning("%s: no old %s; skipping", e.stem, img.name)
            continue
        grey, alpha = _read_png(img)
        if grey.shape != grid.shape:
            log.warning("%s: old image %s does not match grid %s; skipping", e.stem, grey.shape, grid.shape)
            continue
        lr, ud = _flips(e)
        data = np.sinh(grey * np.arcsinh(1.0)).astype(np.float32)  # undo asinh(x)/asinh(1)
        data[grey <= 0] = np.nan  # old PNGs filled outside with 0 and alpha is always 1
        data = np.ascontiguousarray(_unflip(data, lr, ud))

        mask = None
        segm = target / f"{e.stem}_segm.png"
        if segm.exists():
            sgrey, _ = _read_png(segm)
            binary = np.ascontiguousarray(_unflip(sgrey > 0, lr, ud))
            mask = masks.feather(binary, align.FEATHER_PIXELS)

        layer = AlignedLayer(e.stem, e.filter, data, mask, grid.wcs, (0.0, 1.0), LEGACY_FINGERPRINT)
        layers.write_layer(out, layer)
        with fits.open(out, mode="update") as hdul:
            hdul[0].header["IMPORTED"] = (True, "approximate layer from legacy 8-bit PNG")
        log.info("imported %s [%s]", e.stem, e.filter.name)
        count += 1
    return count


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("targets", nargs="+", type=Path)
    p.add_argument("--force", action="store_true", help="overwrite existing aligned layers")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    warnings.filterwarnings("ignore", category=FITSFixedWarning)
    for t in args.targets:
        n = import_target(t, args.force)
        print(f"{t}: imported {n} layers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
