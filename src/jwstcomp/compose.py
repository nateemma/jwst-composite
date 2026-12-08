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

from jwstcomp import blend, colour, layers, masks
from jwstcomp.config import AlignedSource, CompositeConfig, LayerSpec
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


@dataclass
class _Source:
    """One loaded layer, limited to the part of the mosaic it covers (``box``)."""

    intensity: np.ndarray  # (h, w): aligned 0–1 data; composite luminance
    footprint: np.ndarray  # (h, w) bool
    weight: np.ndarray | None  # (h, w) uint8 mask 0–255
    box: tuple[slice, slice]
    grid_shape: tuple[int, int]
    grid_wcs: object
    colour: tuple | None = None  # channel c = intensity × colour[c]
    cube: np.ndarray | None = None  # or channel c = cube[c] (3, h, w)
    level_scale: float = 1.0  # level = clip(intensity / level_scale, 0, 1)

    @property
    def height(self) -> int:
        return self.intensity.shape[0]

    def level(self, rows: slice) -> np.ndarray:
        """0–1 brightness of these rows, for gating."""
        if self.level_scale == 1.0:
            return self.intensity[rows]
        return np.clip(self.intensity[rows] / np.float32(self.level_scale), 0, 1)

    def channel(self, c: int, rows: slice) -> np.ndarray:
        if self.cube is not None:
            return self.cube[c, rows]
        return self.intensity[rows] * np.float32(self.colour[c])


def _load(spec: LayerSpec, target: Path, preview: int | None) -> _Source:
    if isinstance(spec.source, AlignedSource):
        layer = layers.read_layer(layers.aligned_path(target, spec.source.stem), preview)
        footprint = layer.footprint
        level = np.nan_to_num(layer.data, nan=0.0, copy=False)
        rgb = (spec.colour or layer.filter.colour) if spec.colourise else colour.WHITE
        weight = None
        if spec.mask:
            if layer.mask is None:
                log.warning("%s has no segmentation mask; using it unmasked", spec.source.stem)
            else:
                weight = layer.mask
        return _Source(level, footprint, weight, layer.box, tuple(layer.grid_shape),
                       layer.grid_wcs, colour=tuple(rgb))

    path = layers.composite_path(target, spec.source.name, preview)
    cube, footprint, wcs = layers.read_composite(path, planar=True)
    lum = cube.mean(axis=0, dtype=np.float32)
    scale = float(percentile_or(sample_positive(lum), 99.5, 1.0)) or 1.0
    full = (slice(0, footprint.shape[0]), slice(0, footprint.shape[1]))
    if spec.colourise and spec.colour is not None:
        del cube
        return _Source(lum, footprint, None, full, footprint.shape, wcs,
                       colour=tuple(spec.colour), level_scale=scale)
    return _Source(lum, footprint, None, full, footprint.shape, wcs, cube=cube, level_scale=scale)


ADOPTABLE_FIRST = {"add", "screen", "normal", "lighten"}  # modes with f(0, s) = s


def _can_adopt(src: _Source, spec: LayerSpec) -> bool:
    return src.cube is not None and spec.blend in ADOPTABLE_FIRST and not spec.gate


def _strips(h: int) -> list[tuple[int, int]]:
    return [(y0, min(y0 + BLEND_STRIP_ROWS, h)) for y0 in range(0, h, BLEND_STRIP_ROWS)]


def _alpha(src: _Source, spec: LayerSpec, rows: slice) -> np.ndarray:
    alpha = np.where(src.footprint[rows], np.float32(spec.opacity), np.float32(0.0))
    if src.weight is not None:
        alpha *= src.weight[rows]
        alpha *= np.float32(1 / 255)
    return alpha


def _blend_rows(acc: np.ndarray, src: _Source, spec: LayerSpec, rows: slice,
                gate_scale: float | None) -> None:
    """Blend rows ``rows`` (of the source cutout) of one layer into ``acc``."""
    by, bx = src.box
    arows = slice(by.start + rows.start, by.start + rows.stop)
    alpha = _alpha(src, spec, rows)
    if gate_scale is not None:
        base_lum = acc[:, arows, bx].mean(axis=0, dtype=np.float32)
        alpha *= blend.gate_from_luminance(base_lum, src.level(rows), spec.gate_threshold, gate_scale)
    for c in range(3):
        blend.apply_layer(acc[c, arows, bx], src.channel(c, rows), alpha, spec.blend)


def render(
    config: CompositeConfig,
    target: Path,
    preview: int | None = None,
    write_linear: bool = True,
) -> Outputs:
    """Compose all layers of ``config`` and write the PNG (and linear composite).

    The image is held as three float32 planes; each layer is blended one channel at a time
    and only where it has data, so memory is about 4 mosaic-sized float32 arrays plus the
    largest layer.
    """
    target = Path(target)
    out = output_paths(config, target, preview)
    acc: np.ndarray | None = None  # (3, H, W)
    footprint: np.ndarray | None = None
    wcs = None

    for i, spec in enumerate(config.layers, 1):
        log.info("  [%s] (%d/%d) %s %s α=%.2f%s", config.name, i, len(config.layers),
                 spec.source.label(), spec.blend, spec.opacity, " gated" if spec.gate else "")
        src = _load(spec, target, preview)
        if acc is None and _can_adopt(src, spec):
            # first layer onto an empty image: f(0, s) = s for these modes, so the result is
            # alpha × layer. Scale the loaded composite in place and use it as the
            # accumulator, instead of holding a second full-size RGB array.
            def scale(y0, y1, src=src, spec=spec):
                a = _alpha(src, spec, slice(y0, y1))
                for c in range(3):
                    src.cube[c, y0:y1] *= a
            run_strips(scale, _strips(src.height), None)
            acc, footprint, wcs = src.cube, src.footprint.copy(), src.grid_wcs
            del src
            continue
        if acc is None:
            acc = np.zeros((3, *src.grid_shape), dtype=np.float32)
            footprint = np.zeros(src.grid_shape, dtype=bool)
            wcs = src.grid_wcs
        if tuple(src.grid_shape) != acc.shape[1:]:
            raise ValueError(
                f"{config.name}: layer {i} ({spec.source.label()}) is on a {src.grid_shape} grid, "
                f"expected {acc.shape[1:]}; re-run the align step"
            )
        gate = None
        if spec.gate:
            gate = float(percentile_or(planar_luminance_sample(acc, None), 99.5, 1.0)) or 1.0
        run_strips(lambda y0, y1: _blend_rows(acc, src, spec, slice(y0, y1), gate),
                   _strips(src.height), None)
        footprint[src.box] |= src.footprint
        del src

    assert acc is not None and footprint is not None
    white = float(percentile_or(planar_luminance_sample(acc, footprint), config.stretch.white_percentile, 1.0))
    for c in range(3):
        acc[c] /= np.float32(white or 1.0)  # linear composite: white-percentile luminance = 1

    clamp_planar(acc)  # from here on ``acc`` is only read
    writer = None
    if write_linear:
        # compressing the linear composite is slow and releases the GIL: overlap it with
        # the stretch and PNG encoding
        writer = ThreadPoolExecutor(max_workers=1)
        written = writer.submit(layers.write_composite, out.linear, acc, footprint, wcs, planar=True)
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
