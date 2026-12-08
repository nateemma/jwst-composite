"""Render a layer config into an image (research.md R1, R7, R10, R11).

Layers are combined un-stretched; one ratio-preserving stretch is applied at the end.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from jwstcomp import blend, colour, filters, layers, masks
from jwstcomp.config import AlignedSource, CompositeConfig, LayerSpec
from jwstcomp.filters import Filter
from jwstcomp.palette import Palette
from jwstcomp.stretch import (
    clamp_planar,
    display_uint8,
    percentile_or,
    planar_luminance_sample,
    run_strips,
    sample_positive,
)

log = logging.getLogger(__name__)
Image.MAX_IMAGE_PIXELS = None  # mosaics are legitimately huge
PNG_COMPRESS_LEVEL = 6
BLEND_STRIP_ROWS = 512


@dataclass
class Outputs:
    png: Path
    linear: Path


def output_paths(config: CompositeConfig, target: Path, preview: int | None = None) -> Outputs:
    suffix = "_preview" if preview and preview > 1 else ""
    return Outputs(
        png=Path(target) / f"{config.name}{suffix}.png",
        linear=layers.composite_path(target, config.name, preview),
    )


def source_paths(config: CompositeConfig, target: Path, preview: int | None = None) -> list[Path]:
    paths = []
    for spec in config.layers:
        if isinstance(spec.source, AlignedSource):
            paths.append(layers.aligned_path(target, spec.source.stem))
        else:
            paths.append(layers.composite_path(target, spec.source.name, preview))
    return paths


Box = tuple[slice, slice]


@dataclass
class _Source:
    """One loaded layer, limited to the part of the mosaic it covers (``box``)."""

    intensity: np.ndarray  # (h, w): aligned 0–1 data; composite luminance
    footprint: np.ndarray  # (h, w) bool
    weight: np.ndarray | None  # (h, w) uint8 mask 0–255
    box: Box  # mosaic position
    grid_shape: tuple[int, int]
    grid_wcs: object
    colour: tuple | None = None  # channel c = intensity × colour[c]
    cube: np.ndarray | None = None  # or channel c = cube[c] (3, h, w)
    level_scale: float = 1.0  # level = clip(intensity / level_scale, 0, 1)

    def level(self, rows: slice, cols: slice) -> np.ndarray:
        """0–1 brightness, for gating."""
        if self.level_scale == 1.0:
            return self.intensity[rows, cols]
        return np.clip(self.intensity[rows, cols] / np.float32(self.level_scale), 0, 1)

    def channel(self, c: int, rows: slice, cols: slice) -> np.ndarray:
        if self.cube is not None:
            return self.cube[c, rows, cols]
        return self.intensity[rows, cols] * np.float32(self.colour[c])


@dataclass(frozen=True)
class Frame:
    """The part of the mosaic a config renders, and the target's palette."""

    grid_shape: tuple[int, int]
    box: Box
    palette: Palette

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


def frame_for(config: CompositeConfig, target: Path, preview: int | None = None) -> Frame | None:
    """Frame and palette from the target's aligned layers (headers only).

    ``crop: nircam`` frames the NIRCam data (all data if there is no NIRCam); ``data`` frames
    all exposures; ``none`` the whole mosaic. Returns None if the target has no aligned layers.
    """
    infos = layers.target_layers(target)
    if not infos:
        return None
    grid = infos[0].grid_shape
    pal = Palette.for_filters([i.filter for i in infos], config.palette)
    full = (slice(0, grid[0]), slice(0, grid[1]))
    if config.crop == "none":
        box = full
    else:
        chosen = infos
        if config.crop == "nircam":
            chosen = [i for i in infos if i.instrument == "NIRCAM"] or infos
        box = _union([i.data_box for i in chosen]) or full
    if preview and preview > 1:
        grid = (grid[0] // preview, grid[1] // preview)
        box = _shrink_box(box, preview, grid)
    return Frame(tuple(grid), box, pal)


def _palette_rgb(value, own: Filter | None, pal: Palette):
    if value is None:
        return pal.colour(own)
    if isinstance(value, str):
        return pal.colour(filters.FILTERS[value])
    return value


def _shift_wcs(wcs, origin):
    """WCS of the whole mosaic from that of a cutout at ``origin``."""
    if wcs is None:
        return None
    w = wcs.deepcopy()
    w.wcs.crpix = w.wcs.crpix + np.array([origin[1], origin[0]])
    return w


def _load(spec: LayerSpec, target: Path, preview: int | None, pal: Palette) -> _Source:
    if isinstance(spec.source, AlignedSource):
        layer = layers.read_layer(layers.aligned_path(target, spec.source.stem), preview)
        footprint = layer.footprint
        level = np.nan_to_num(layer.data, nan=0.0, copy=False)
        rgb = _palette_rgb(spec.colour, layer.filter, pal) if spec.colourise else colour.WHITE
        weight = None
        if spec.mask:
            if layer.mask is None:
                log.warning("%s has no segmentation mask; using it unmasked", spec.source.stem)
            else:
                weight = layer.mask
        return _Source(level, footprint, weight, layer.box, tuple(layer.grid_shape),
                       layer.grid_wcs, colour=tuple(rgb))

    path = layers.composite_path(target, spec.source.name, preview)
    origin, grid = layers.composite_placement(path)
    cube, footprint, wcs = layers.read_composite(path, planar=True)
    lum = cube.mean(axis=0, dtype=np.float32)
    scale = float(percentile_or(sample_positive(lum), 99.5, 1.0)) or 1.0
    h, w = footprint.shape
    box = (slice(origin[0], origin[0] + h), slice(origin[1], origin[1] + w))
    grid = tuple(grid) if grid else (h, w)
    grid_wcs = _shift_wcs(wcs, origin)
    if spec.colourise and spec.colour is not None:
        del cube
        return _Source(lum, footprint, None, box, grid, grid_wcs,
                       colour=tuple(_palette_rgb(spec.colour, None, pal)), level_scale=scale)
    return _Source(lum, footprint, None, box, grid, grid_wcs, cube=cube, level_scale=scale)


ADOPTABLE_FIRST = {"add", "screen", "normal", "lighten"}  # modes with f(0, s) = s


def _strips(h: int) -> list[tuple[int, int]]:
    return [(y0, min(y0 + BLEND_STRIP_ROWS, h)) for y0 in range(0, h, BLEND_STRIP_ROWS)]


def _alpha(src: _Source, spec: LayerSpec, rows: slice, cols: slice) -> np.ndarray:
    alpha = np.where(src.footprint[rows, cols], np.float32(spec.opacity), np.float32(0.0))
    if src.weight is not None:
        alpha *= src.weight[rows, cols]
        alpha *= np.float32(1 / 255)
    return alpha


def _overlap(src_box: Box, frame_box: Box) -> tuple[Box, Box] | None:
    """(slices into the source, slices into the frame) where they overlap, or None."""
    y0, y1 = max(src_box[0].start, frame_box[0].start), min(src_box[0].stop, frame_box[0].stop)
    x0, x1 = max(src_box[1].start, frame_box[1].start), min(src_box[1].stop, frame_box[1].stop)
    if y1 <= y0 or x1 <= x0:
        return None
    sy, sx, fy, fx = src_box[0].start, src_box[1].start, frame_box[0].start, frame_box[1].start
    return ((slice(y0 - sy, y1 - sy), slice(x0 - sx, x1 - sx)),
            (slice(y0 - fy, y1 - fy), slice(x0 - fx, x1 - fx)))


def _blend(acc: np.ndarray, src: _Source, spec: LayerSpec, s: Box, a: Box, gate_scale) -> None:
    """Blend the source area ``s`` onto accumulator area ``a`` (same size), in row strips."""
    def rows(r0, r1):
        sr = slice(s[0].start + r0, s[0].start + r1)
        ar = slice(a[0].start + r0, a[0].start + r1)
        alpha = _alpha(src, spec, sr, s[1])
        if gate_scale is not None:
            base_lum = acc[:, ar, a[1]].mean(axis=0, dtype=np.float32)
            alpha *= blend.gate_from_luminance(base_lum, src.level(sr, s[1]), spec.gate_threshold, gate_scale)
        for c in range(3):
            blend.apply_layer(acc[c, ar, a[1]], src.channel(c, sr, s[1]), alpha, spec.blend)

    run_strips(rows, _strips(s[0].stop - s[0].start), None)


def render(
    config: CompositeConfig,
    target: Path,
    preview: int | None = None,
    write_linear: bool = True,
) -> Outputs:
    """Compose all layers of ``config`` and write the PNG (and linear composite).

    Only the config's frame (``crop``) is rendered. The image is held as three float32
    planes; each layer is blended one channel at a time, in row strips, only where it
    overlaps the frame.
    """
    target = Path(target)
    out = output_paths(config, target, preview)
    frame = frame_for(config, target, preview)
    pal = frame.palette if frame else Palette.for_filters([], config.palette)
    acc: np.ndarray | None = None  # (3, H, W) over the frame
    footprint: np.ndarray | None = None
    wcs = None

    for i, spec in enumerate(config.layers, 1):
        log.info("  [%s] (%d/%d) %s %s α=%.2f%s", config.name, i, len(config.layers),
                 spec.source.label(), spec.blend, spec.opacity, " gated" if spec.gate else "")
        src = _load(spec, target, preview, pal)
        if frame is None:  # no aligned layers (composites only): frame = first source
            frame = Frame(src.grid_shape, src.box, pal)
        if tuple(src.grid_shape) != tuple(frame.grid_shape):
            raise ValueError(
                f"{config.name}: layer {i} ({spec.source.label()}) is on a {src.grid_shape} grid, "
                f"expected {frame.grid_shape}; re-run the align step"
            )
        if wcs is None:
            wcs = src.grid_wcs.slice(frame.box) if src.grid_wcs is not None else None
        overlap = _overlap(src.box, frame.box)
        if overlap is None:
            log.info("  [%s] %s is outside the frame; skipped", config.name, spec.source.label())
            continue
        s_box, a_box = overlap
        if acc is None and src.cube is not None and src.box == frame.box \
                and spec.blend in ADOPTABLE_FIRST and not spec.gate:
            # first layer onto an empty image: f(0, s) = s for these modes, so the result is
            # alpha × layer. Scale the loaded composite in place and use it as the
            # accumulator, instead of holding a second RGB array.
            def scale(y0, y1, src=src, spec=spec):
                a = _alpha(src, spec, slice(y0, y1), slice(None))
                for c in range(3):
                    src.cube[c, y0:y1] *= a
            run_strips(scale, _strips(src.cube.shape[1]), None)
            acc, footprint = src.cube, src.footprint.copy()
            continue
        if acc is None:
            acc = np.zeros((3, *frame.shape), dtype=np.float32)
            footprint = np.zeros(frame.shape, dtype=bool)
        gate = None
        if spec.gate:
            gate = float(percentile_or(planar_luminance_sample(acc, None), 99.5, 1.0)) or 1.0
        _blend(acc, src, spec, s_box, a_box, gate)
        footprint[a_box] |= src.footprint[s_box]
        del src

    if acc is None:
        raise ValueError(f"{config.name}: no layer overlaps the {config.crop!r} frame")
    white = float(percentile_or(planar_luminance_sample(acc, footprint), config.stretch.white_percentile, 1.0))
    for c in range(3):
        acc[c] /= np.float32(white or 1.0)  # linear composite: white-percentile luminance = 1

    clamp_planar(acc)  # from here on ``acc`` is only read
    origin = (frame.box[0].start, frame.box[1].start)
    writer = None
    if write_linear:
        # compressing the linear composite is slow and releases the GIL: overlap it with
        # the stretch and PNG encoding
        writer = ThreadPoolExecutor(max_workers=1)
        written = writer.submit(layers.write_composite, out.linear, acc, footprint, wcs,
                                planar=True, origin=origin, grid_shape=frame.grid_shape)
    try:
        image = display_uint8(
            acc, footprint, config.stretch.soft, config.stretch.white_percentile,
            config.stretch.black_percentile, flip=True, clamp=False,
        )
        with layers.atomic_write(out.png) as tmp:
            Image.fromarray(image, mode="RGB").save(tmp, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
    finally:
        if writer is not None:
            writer.shutdown(wait=True)
    if writer is not None:
        written.result()  # re-raise a failed linear write
    return out
