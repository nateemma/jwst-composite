"""Render a target's background and LRGB composite from its merged filter layers.

background = Σ NIRCam filters × palette colour × weight (all filters if there is no NIRCam);
composite  = background brightness with the colour of Σ all filters (``lrgb.combine``).
Both are combined linearly; each output image gets exactly one display stretch.
See specs/002-lrgb-tile-merge/research.md R1, R5, R7.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from astropy.io import fits
from PIL import Image

from jwstcomp import layers, lrgb, merge
from jwstcomp.palette import Palette
from jwstcomp.settings import FilterGroup, Settings, palette as settings_palette
from jwstcomp.stretch import (
    clamp_planar,
    display_uint8,
    percentile_or,
    planar_luminance_sample,
    run_strips,
)

log = logging.getLogger(__name__)
Image.MAX_IMAGE_PIXELS = None  # mosaics are legitimately huge
PNG_COMPRESS_LEVEL = 6
STRIP_ROWS = 512
RENDER_VERSION = 1
BACKGROUND, COMPOSITE = "background", "composite"
COMPOSE_BYTES_PER_PIXEL = 36  # background + colour planes, strength map, 8-bit image

Box = tuple[slice, slice]


@dataclass(frozen=True)
class Outputs:
    background_png: Path
    composite_png: Path
    background_linear: Path
    composite_linear: Path

    @property
    def all(self) -> list[Path]:
        return [self.background_linear, self.background_png, self.composite_linear, self.composite_png]


def output_paths(target: Path, preview: int | None = None) -> Outputs:
    suffix = "_preview" if preview and preview > 1 else ""
    target = Path(target)
    return Outputs(
        target / f"{BACKGROUND}{suffix}.png",
        target / f"{COMPOSITE}{suffix}.png",
        layers.composite_path(target, BACKGROUND, preview),
        layers.composite_path(target, COMPOSITE, preview),
    )


@dataclass(frozen=True)
class Frame:
    """The part of the mosaic that is rendered."""

    grid_shape: tuple[int, int]
    box: Box

    @property
    def shape(self) -> tuple[int, int]:
        return self.box[0].stop - self.box[0].start, self.box[1].stop - self.box[1].start


def _union(boxes: list[Box]) -> Box | None:
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return None
    return (slice(min(b[0].start for b in boxes), max(b[0].stop for b in boxes)),
            slice(min(b[1].start for b in boxes), max(b[1].stop for b in boxes)))


def _shrink_box(box: Box, n: int, grid: tuple[int, int]) -> Box:
    return (slice(box[0].start // n, min(-(-box[0].stop // n), grid[0])),
            slice(box[1].start // n, min(-(-box[1].stop // n), grid[1])))


def frame_for(target: Path, groups: list[FilterGroup], crop: str, preview: int | None = None) -> Frame | None:
    """Frame from the aligned files' headers: ``nircam`` frames the NIRCam data (all data if
    there is none), ``data`` all data, ``none`` the whole mosaic. None if nothing is aligned."""
    infos = [layers.layer_info(layers.aligned_path(target, s)) for g in groups for s in g.stems]
    if not infos:
        return None
    grid = tuple(infos[0].grid_shape)
    full = (slice(0, grid[0]), slice(0, grid[1]))
    if crop == "none":
        box = full
    else:
        chosen = infos
        if crop == "nircam":
            chosen = [i for i in infos if i.instrument == "NIRCAM"] or infos
        box = _union([i.data_box for i in chosen]) or full
    if preview and preview > 1:
        grid = (grid[0] // preview, grid[1] // preview)
        box = _shrink_box(box, preview, grid)
    return Frame(grid, box)


def background_groups(groups: list[FilterGroup]) -> list[FilterGroup]:
    """NIRCam filters, or every filter if the target has no NIRCam data."""
    return [g for g in groups if g.instrument == "NIRCAM"] or list(groups)


def _accumulate(acc: np.ndarray, footprint: np.ndarray, groups: list[FilterGroup], target: Path,
                preview: int | None, frame: Frame, pal: Palette):
    """Add weight × merged layer × palette colour of each group into planar ``acc`` (frame
    area). Returns the frame's WCS (None if no layer could be read)."""
    wcs = None
    for g in groups:
        path = merge.merged_path(target, g.name, preview)
        layer = layers.read_layer(path)
        if tuple(layer.grid_shape) != tuple(frame.grid_shape):
            raise ValueError(f"{path.name}: grid {tuple(layer.grid_shape)} differs from "
                             f"{frame.grid_shape}; re-run the merge step")
        if wcs is None:
            wcs = layer.grid_wcs.slice(frame.box)
        y0, y1 = max(layer.box[0].start, frame.box[0].start), min(layer.box[0].stop, frame.box[0].stop)
        x0, x1 = max(layer.box[1].start, frame.box[1].start), min(layer.box[1].stop, frame.box[1].stop)
        if g.weight == 0 or y1 <= y0 or x1 <= x0:
            continue
        rgb = [np.float32(v * g.weight) for v in pal.colour(g.filter)]
        ly, lx = layer.box[0].start, layer.box[1].start
        fy, fx = frame.box[0].start, frame.box[1].start

        def rows(r0, r1, layer=layer, rgb=rgb, ly=ly, lx=lx, fy=fy, fx=fx, y0=y0, x0=x0, x1=x1):
            data = layer.data[y0 - ly + r0 : y0 - ly + r1, x0 - lx : x1 - lx]
            fp = np.isfinite(data)
            vals = np.where(fp, data, np.float32(0))
            a = (slice(y0 - fy + r0, y0 - fy + r1), slice(x0 - fx, x1 - fx))
            footprint[a] |= fp
            for c in range(3):
                acc[c][a] += vals * rgb[c]

        run_strips(rows, [(r, min(r + STRIP_ROWS, y1 - y0)) for r in range(0, y1 - y0, STRIP_ROWS)], None)
        del layer
    return wcs


def render_fingerprint(target: Path, settings: Settings, groups: list[FilterGroup],
                       preview: int | None = None) -> str:
    """Identifies everything the images depend on: settings and the merged layers."""
    h = hashlib.sha256(f"render={RENDER_VERSION};{settings.image_key()};".encode())
    for g in groups:
        p = merge.merged_path(target, g.name, preview)
        mtime = p.stat().st_mtime_ns if p.exists() else 0
        h.update(f"{g.name}:{g.weight:g}:{mtime};".encode())
    return h.hexdigest()[:32]


def is_up_to_date(target: Path, settings: Settings, groups: list[FilterGroup],
                  preview: int | None = None) -> bool:
    out = output_paths(target, preview)
    if not all(p.exists() for p in out.all):
        return False
    if fits.getheader(out.composite_linear, 0).get("RENDERFP") != render_fingerprint(
            target, settings, groups, preview):
        return False
    return out.composite_png.stat().st_mtime_ns >= out.composite_linear.stat().st_mtime_ns


def _write_png(path: Path, planar: np.ndarray, footprint: np.ndarray, settings: Settings) -> None:
    s = settings.stretch
    image = display_uint8(planar, footprint, s.soft, s.white_percentile, s.black_percentile,
                          flip=True, clamp=False)
    with layers.atomic_write(path) as tmp:
        Image.fromarray(image, mode="RGB").save(tmp, format="PNG", compress_level=PNG_COMPRESS_LEVEL)


def render(target: Path, settings: Settings, groups: list[FilterGroup],
           preview: int | None = None) -> Outputs:
    """Write the background and composite (PNG and linear FITS) of a target."""
    target = Path(target)
    out = output_paths(target, preview)
    frame = frame_for(target, groups, settings.crop, preview)
    if frame is None:
        raise ValueError("no aligned layers")
    pal = settings_palette(groups, settings)
    origin = (frame.box[0].start, frame.box[1].start)
    fingerprint = render_fingerprint(target, settings, groups, preview)

    bg = np.zeros((3, *frame.shape), dtype=np.float32)
    bg_fp = np.zeros(frame.shape, dtype=bool)
    bg_groups = background_groups(groups)
    log.info("  background: %s", ", ".join(g.name for g in bg_groups))
    wcs = _accumulate(bg, bg_fp, bg_groups, target, preview, frame, pal)
    if not bg_fp.any():
        raise ValueError(f"no background data inside the {settings.crop!r} frame")
    white = float(percentile_or(planar_luminance_sample(bg, bg_fp),
                                settings.stretch.white_percentile, 1.0)) or 1.0
    scale = np.float32(1.0 / white)
    for c in range(3):
        bg[c] *= scale  # linear background: white-percentile luminance = 1
    clamp_planar(bg)
    layers.write_composite(out.background_linear, bg, bg_fp, wcs, planar=True, origin=origin,
                           grid_shape=frame.grid_shape)
    _write_png(out.background_png, bg, bg_fp, settings)

    colour = np.zeros_like(bg)
    colour_fp = np.zeros(frame.shape, dtype=bool)
    log.info("  colour: %s", ", ".join(g.name for g in groups))
    _accumulate(colour, colour_fp, groups, target, preview, frame, pal)
    for c in range(3):
        colour[c] *= scale
    clamp_planar(colour)
    lrgb.combine(bg, colour, colour_fp, settings.colour_strength, settings.colour_signal)
    del colour, colour_fp
    layers.write_composite(out.composite_linear, bg, bg_fp, wcs, planar=True, origin=origin,
                           grid_shape=frame.grid_shape,
                           extra={"RENDERFP": (fingerprint, "settings + merged layers")})
    _write_png(out.composite_png, bg, bg_fp, settings)  # last: marks the render complete
    return out
