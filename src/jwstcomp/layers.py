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

FORMAT_VERSION = 2  # 2: layers are cutouts placed by ORIGINY/ORIGINX in a GRIDNY × GRIDNX mosaic
ALIGNED_DIR = "aligned"
COMPOSITES_DIR = "composites"


@contextlib.contextmanager
def atomic_write(path: Path) -> Iterator[Path]:
    """Yield a temporary path next to ``path``; rename it into place only on success.

    The temporary name is unique per process, so parallel workers writing the same file
    (e.g. a shared preview cache) cannot collide; the rename is atomic and the last wins.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        yield tmp
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


GZIP_LEVEL = 1


def _use_fast_gzip() -> None:
    """astropy compresses each tile with ``gzip.compress`` at level 9 and has no option for
    it. Level 1 is ~3.4× faster for ~6% larger files (NGC628), and the data read back is
    bit-identical (any gzip level decompresses the same). Called before each write rather
    than at import, so importing jwstcomp changes nothing; if astropy's internals change,
    writes simply stay at level 9."""
    try:
        from astropy.io.fits.hdu.compressed import _codecs
    except ImportError:  # pragma: no cover
        return
    current = getattr(_codecs, "gzip_compress", None)
    if current is not None and getattr(current, "_jwstcomp", False) is False:
        import functools
        import gzip

        fast = functools.partial(gzip.compress, compresslevel=GZIP_LEVEL)
        fast._jwstcomp = True
        _codecs.gzip_compress = fast


def _compressed(data: np.ndarray, header: fits.Header | None, name: str) -> fits.CompImageHDU:
    _use_fast_gzip()
    return fits.CompImageHDU(
        data=data, header=header, name=name, compression_type="GZIP_2", quantize_level=0.0
    )


@dataclass
class AlignedLayer:
    """One exposure on the mosaic grid.

    Only the part of the mosaic the exposure covers is stored: ``data``/``mask`` are a
    cutout whose top-left pixel sits at ``origin`` (y, x) in a mosaic of ``grid_shape``.
    ``wcs`` describes the cutout. A layer that covers the whole mosaic has origin (0, 0).
    """

    stem: str
    filter: Filter
    data: np.ndarray  # float32 (ny, nx), 0–1, NaN outside footprint
    mask: np.ndarray | None  # uint8 (ny, nx) 0–255
    wcs: WCS
    clip: tuple[float, float]
    fingerprint: str
    origin: tuple[int, int] = (0, 0)
    grid_shape: tuple[int, int] | None = None

    def __post_init__(self):
        if self.grid_shape is None:
            self.grid_shape = tuple(self.data.shape)

    @property
    def footprint(self) -> np.ndarray:
        """Covered pixels of the cutout."""
        return np.isfinite(self.data)

    @property
    def box(self) -> tuple[slice, slice]:
        """Where the cutout sits in the mosaic."""
        y0, x0 = self.origin
        return slice(y0, y0 + self.data.shape[0]), slice(x0, x0 + self.data.shape[1])

    @property
    def grid_wcs(self) -> WCS:
        """WCS of the whole mosaic."""
        w = self.wcs.deepcopy()
        w.wcs.crpix = w.wcs.crpix + np.array([self.origin[1], self.origin[0]])
        return w

    def full_data(self) -> np.ndarray:
        """The data placed in a full-mosaic array (NaN elsewhere)."""
        out = np.full(self.grid_shape, np.nan, dtype=np.float32)
        out[self.box] = self.data
        return out

    def full_mask(self) -> np.ndarray | None:
        if self.mask is None:
            return None
        out = np.zeros(self.grid_shape, dtype=np.uint8)
        out[self.box] = self.mask
        return out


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
    h["ORIGINY"] = (int(layer.origin[0]), "cutout row 0 in the mosaic")
    h["ORIGINX"] = (int(layer.origin[1]), "cutout column 0 in the mosaic")
    h["GRIDNY"] = (int(layer.grid_shape[0]), "mosaic rows")
    h["GRIDNX"] = (int(layer.grid_shape[1]), "mosaic columns")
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
        small = shrink(_read_layer(path), preview)
        cache.parent.mkdir(exist_ok=True)
        write_layer(cache, small)
        return small
    return _read_layer(path)


def shrink(layer: AlignedLayer, n: int) -> AlignedLayer:
    """Average n×n blocks of the *mosaic* grid (blocks line up across layers)."""
    gy, gx = layer.grid_shape[0] // n, layer.grid_shape[1] // n
    y0, x0 = layer.origin
    ny, nx = layer.data.shape
    # expand the cutout to whole mosaic blocks, then trim to the shrunk mosaic
    by0, bx0 = y0 // n, x0 // n
    by1, bx1 = min(-(-(y0 + ny) // n), gy), min(-(-(x0 + nx) // n), gx)
    if by1 <= by0 or bx1 <= bx0:  # entirely in the trimmed edge
        by1, bx1 = by0 + 1, bx0 + 1
    shape = ((by1 - by0) * n, (bx1 - bx0) * n)
    data = np.full(shape, np.nan, dtype=np.float32)
    mask = np.zeros(shape, dtype=np.uint8) if layer.mask is not None else None
    oy, ox = y0 - by0 * n, x0 - bx0 * n
    hy, hx = min(ny, shape[0] - oy), min(nx, shape[1] - ox)
    data[oy : oy + hy, ox : ox + hx] = layer.data[:hy, :hx]
    if mask is not None:
        mask[oy : oy + hy, ox : ox + hx] = layer.mask[:hy, :hx]
    small_grid = layer.grid_wcs.slice((slice(None, None, n), slice(None, None, n)))
    return AlignedLayer(
        stem=layer.stem,
        filter=layer.filter,
        data=block_reduce(data, n),
        mask=block_reduce(mask, n) if mask is not None else None,
        wcs=small_grid.slice((slice(by0, by1), slice(bx0, bx1))),
        clip=layer.clip,
        fingerprint=layer.fingerprint,
        origin=(by0, bx0),
        grid_shape=(gy, gx),
    )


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
        origin=(h.get("ORIGINY", 0), h.get("ORIGINX", 0)),
        grid_shape=(h["GRIDNY"], h["GRIDNX"]) if "GRIDNY" in h else None,
    )


# ---- linear composites -------------------------------------------------------------


def composite_path(target: Path, name: str, preview: int | None = None) -> Path:
    suffix = f"_preview{preview}" if preview and preview > 1 else ""
    return Path(target) / COMPOSITES_DIR / f"{name}{suffix}.fits"


def write_composite(path: Path, rgb: np.ndarray, footprint: np.ndarray, wcs: WCS | None,
                    planar: bool = False) -> None:
    """Store an un-stretched RGB composite as a (3, ny, nx) float32 cube plus footprint.

    ``rgb`` is (ny, nx, 3), or (3, ny, nx) with ``planar=True``.
    """
    header = wcs.to_header() if wcs is not None else fits.Header()
    primary = fits.PrimaryHDU()
    primary.header["JCFORMAT"] = FORMAT_VERSION
    cube = rgb.astype(np.float32, copy=False) if planar else np.moveaxis(rgb.astype(np.float32), 2, 0)
    hdus = [
        primary,
        _compressed(cube, header, "RGB"),
        _compressed(footprint.astype(np.uint8), header, "FOOTPRNT"),
    ]
    with atomic_write(path) as tmp:
        fits.HDUList(hdus).writeto(tmp)


def read_composite(path: Path, planar: bool = False) -> tuple[np.ndarray, np.ndarray, WCS | None]:
    """Return (rgb, footprint bool, celestial WCS or None).

    ``rgb`` is float32 (ny, nx, 3), or (3, ny, nx) with ``planar=True`` (no copy).
    """
    with fits.open(path, memmap=False) as hdul:
        hdu = hdul["RGB"]
        nc, ny, nx = hdu.shape
        cube = np.empty((nc, ny, nx), dtype=np.float32)  # native byte order
        for c in range(nc):  # one plane at a time: no whole-cube big-endian copy
            cube[c] = hdu.section[c]
        footprint = np.asarray(hdul["FOOTPRNT"].data).astype(bool)
        header = hdul["FOOTPRNT"].header
        wcs = WCS(header).celestial if "CTYPE1" in header else None
    if planar:
        return cube, footprint, wcs
    return np.ascontiguousarray(np.moveaxis(cube, 0, 2)), footprint, wcs
