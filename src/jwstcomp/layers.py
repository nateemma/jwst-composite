"""Full-precision intermediates on disk: aligned layers and linear composites.

Everything is float32 (masks uint8), losslessly tile-compressed FITS with the mosaic WCS
(Constitution Principle II).
"""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

from jwstcomp import filters
from jwstcomp.filters import Filter
from jwstcomp.stretch import block_reduce

FORMAT_VERSION = 1
ALIGNED_DIR = "aligned"
COMPOSITES_DIR = "composites"


@contextlib.contextmanager
def atomic_write(path: Path) -> Iterator[Path]:
    """Yield a temporary path next to ``path``; rename it into place only on success."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        yield tmp
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _compressed(data: np.ndarray, header: fits.Header | None, name: str) -> fits.CompImageHDU:
    return fits.CompImageHDU(
        data=data, header=header, name=name, compression_type="GZIP_2", quantize_level=0.0
    )


@dataclass
class AlignedLayer:
    stem: str
    filter: Filter
    data: np.ndarray  # float32 (ny, nx), 0–1, NaN outside footprint
    mask: np.ndarray | None  # uint8 (ny, nx) 0–255
    wcs: WCS
    clip: tuple[float, float]
    fingerprint: str

    @property
    def footprint(self) -> np.ndarray:
        return np.isfinite(self.data)


def aligned_path(target: Path, stem: str) -> Path:
    return Path(target) / ALIGNED_DIR / f"{stem}.fits"


def write_layer(path: Path, layer: AlignedLayer) -> None:
    primary = fits.PrimaryHDU()
    h = primary.header
    h["JCFORMAT"] = (FORMAT_VERSION, "jwstcomp intermediate format version")
    h["STEM"] = layer.stem
    h["FILTER"] = layer.filter.name
    h["INSTRUME"] = layer.filter.instrument
    h["CLIPLO"] = float(layer.clip[0])
    h["CLIPHI"] = float(layer.clip[1])
    h["FINGERPR"] = layer.fingerprint
    hdus = [primary, _compressed(layer.data.astype(np.float32), layer.wcs.to_header(), "SCI")]
    if layer.mask is not None:
        hdus.append(_compressed(layer.mask.astype(np.uint8), layer.wcs.to_header(), "MASK"))
    with atomic_write(path) as tmp:
        fits.HDUList(hdus).writeto(tmp)


def read_layer_header(path: Path) -> fits.Header:
    return fits.getheader(path, 0)


def preview_cache_path(path: Path, preview: int) -> Path:
    """Where the shrunk copy of an aligned layer is cached: ``aligned/preview<N>/<stem>.fits``."""
    return Path(path).parent / f"preview{preview}" / Path(path).name


def read_layer(path: Path, preview: int | None = None) -> AlignedLayer:
    """Read an aligned layer, optionally shrunk by ``preview``.

    Shrunk layers are cached next to the full one and reused while they are newer than it,
    so repeated previews do not decompress the full-resolution data again.
    """
    if preview and preview > 1:
        cache = preview_cache_path(path, preview)
        if cache.exists() and cache.stat().st_mtime_ns >= Path(path).stat().st_mtime_ns:
            return read_layer(cache)
        layer = _read_layer(path)
        small = AlignedLayer(
            stem=layer.stem,
            filter=layer.filter,
            data=block_reduce(layer.data, preview),
            mask=block_reduce(layer.mask, preview) if layer.mask is not None else None,
            wcs=layer.wcs.slice((slice(None, None, preview), slice(None, None, preview))),
            clip=layer.clip,
            fingerprint=layer.fingerprint,
        )
        cache.parent.mkdir(exist_ok=True)
        write_layer(cache, small)
        return small
    return _read_layer(path)


def _read_layer(path: Path) -> AlignedLayer:
    with fits.open(path, memmap=False) as hdul:
        h = hdul[0].header
        sci = hdul["SCI"]
        data = np.asarray(sci.data, dtype=np.float32)
        wcs = WCS(sci.header).celestial
        mask = np.asarray(hdul["MASK"].data, dtype=np.uint8) if "MASK" in hdul else None
    return AlignedLayer(
        stem=h["STEM"],
        filter=filters.lookup(h["FILTER"], h.get("INSTRUME")),
        data=data,
        mask=mask,
        wcs=wcs,
        clip=(h["CLIPLO"], h["CLIPHI"]),
        fingerprint=h["FINGERPR"],
    )


# ---- linear composites -------------------------------------------------------------


def composite_path(target: Path, name: str, preview: int | None = None) -> Path:
    suffix = f"_preview{preview}" if preview and preview > 1 else ""
    return Path(target) / COMPOSITES_DIR / f"{name}{suffix}.fits"


def write_composite(path: Path, rgb: np.ndarray, footprint: np.ndarray, wcs: WCS | None) -> None:
    """Store an un-stretched RGB composite as a (3, ny, nx) float32 cube plus footprint."""
    header = wcs.to_header() if wcs is not None else fits.Header()
    primary = fits.PrimaryHDU()
    primary.header["JCFORMAT"] = FORMAT_VERSION
    cube = np.moveaxis(rgb.astype(np.float32), 2, 0)
    hdus = [
        primary,
        _compressed(cube, header, "RGB"),
        _compressed(footprint.astype(np.uint8), header, "FOOTPRNT"),
    ]
    with atomic_write(path) as tmp:
        fits.HDUList(hdus).writeto(tmp)


def read_composite(path: Path) -> tuple[np.ndarray, np.ndarray, WCS | None]:
    """Return (rgb (ny, nx, 3) float32, footprint bool, celestial WCS or None)."""
    with fits.open(path, memmap=False) as hdul:
        rgb = np.moveaxis(np.asarray(hdul["RGB"].data, dtype=np.float32), 0, 2)
        footprint = np.asarray(hdul["FOOTPRNT"].data).astype(bool)
        header = hdul["FOOTPRNT"].header
        wcs = WCS(header).celestial if "CTYPE1" in header else None
    return np.ascontiguousarray(rgb), footprint, wcs
