"""Render a layer config into an image (research.md R1, R7, R10, R11).

Layers are combined un-stretched; one ratio-preserving stretch is applied at the end.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from jwstcomp import blend, colour, layers, masks
from jwstcomp.config import AlignedSource, CompositeConfig, LayerSpec
from jwstcomp.stretch import lupton_asinh

log = logging.getLogger(__name__)
Image.MAX_IMAGE_PIXELS = None  # mosaics are legitimately huge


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


def _load(spec: LayerSpec, target: Path, preview: int | None):
    """Return (rgb, footprint, level 0–1, mask weight or None, wcs) for one layer."""
    if isinstance(spec.source, AlignedSource):
        layer = layers.read_layer(layers.aligned_path(target, spec.source.stem), preview)
        footprint = layer.footprint
        level = np.nan_to_num(layer.data, nan=0.0)
        if spec.colourise:
            rgb = colour.colourise(level, spec.colour or layer.filter.colour)
        else:
            rgb = colour.colourise(level, colour.WHITE)
        weight = None
        if spec.mask:
            if layer.mask is None:
                log.warning("%s has no segmentation mask; using it unmasked", spec.source.stem)
            else:
                weight = masks.mask_weight(layer.mask)
        return rgb, footprint, level, weight, layer.wcs

    path = layers.composite_path(target, spec.source.name, preview)
    rgb, footprint, wcs = layers.read_composite(path)
    lum = colour.luminance(rgb)
    positive = lum[lum > 0]
    scale = float(np.percentile(positive, 99.5)) if positive.size else 1.0
    level = np.clip(lum / (scale or 1.0), 0, 1).astype(np.float32)
    if spec.colourise and spec.colour is not None:
        rgb = colour.colourise(lum, spec.colour)
    return rgb, footprint, level, None, wcs


def render(
    config: CompositeConfig,
    target: Path,
    preview: int | None = None,
    write_linear: bool = True,
) -> Outputs:
    """Compose all layers of ``config`` and write the PNG (and linear composite)."""
    target = Path(target)
    out = output_paths(config, target, preview)
    acc: np.ndarray | None = None
    footprint: np.ndarray | None = None
    wcs = None

    for i, spec in enumerate(config.layers, 1):
        log.info("  [%s] (%d/%d) %s %s α=%.2f%s", config.name, i, len(config.layers),
                 spec.source.label(), spec.blend, spec.opacity, " gated" if spec.gate else "")
        rgb, fp, level, weight, layer_wcs = _load(spec, target, preview)
        wcs = wcs or layer_wcs
        if acc is None:
            acc = np.zeros_like(rgb)
            footprint = np.zeros(fp.shape, dtype=bool)
        if rgb.shape != acc.shape:
            raise ValueError(
                f"{config.name}: layer {i} ({spec.source.label()}) has shape {rgb.shape[:2]}, "
                f"expected {acc.shape[:2]}; re-run the align step"
            )
        alpha = np.where(fp, np.float32(spec.opacity), np.float32(0.0))
        if weight is not None:
            alpha *= weight
        if spec.gate:
            alpha *= blend.gate_mask(acc, level, spec.gate_threshold)
        blend.apply_layer(acc, rgb, alpha, spec.blend)
        footprint |= fp
        del rgb, fp, level, weight, alpha

    assert acc is not None and footprint is not None
    lum = colour.luminance(acc)
    sample = lum[footprint & (lum > 0)]
    white = float(np.percentile(sample, config.stretch.white_percentile)) if sample.size else 1.0
    acc /= np.float32(white or 1.0)  # linear composite: white-percentile luminance = 1

    if write_linear:
        layers.write_composite(out.linear, acc, footprint, wcs)

    display = lupton_asinh(
        acc, footprint, config.stretch.soft, config.stretch.white_percentile,
        config.stretch.black_percentile,
    )
    del acc
    image = np.round(display * 255.0).astype(np.uint8)
    del display
    image = np.flipud(image)  # FITS row 0 is the bottom: put north at the top
    with layers.atomic_write(out.png) as tmp:
        Image.fromarray(image, mode="RGB").save(tmp, format="PNG")
    return out
