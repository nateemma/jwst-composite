"""Measure a rendered target against specs/002-lrgb-tile-merge success criteria.

    python experiments/lrgb_check.py TARGET [--filter F770W] [--preview N]

SC-001  composite luminance vs background luminance (linear composites)
SC-002  dark-pixel share (< 5 % brightness) of composite.png, background.png, composite_masked.png
SC-003  clipped-white share of the same images
SC-004  merged-layer median just inside vs just outside file overlaps (one filter)
"""

from __future__ import annotations

import argparse
import warnings
from pathlib import Path

import numpy as np
from astropy.wcs import FITSFixedWarning
from PIL import Image
from scipy import ndimage

from jwstcomp import fitsio, layers, merge, settings

warnings.filterwarnings("ignore", category=FITSFixedWarning)
Image.MAX_IMAGE_PIXELS = None


def luminance_agreement(target: Path, preview: int | None) -> None:
    bg, fp, _ = layers.read_composite(layers.composite_path(target, "background", preview), planar=True)
    comp, _, _ = layers.read_composite(layers.composite_path(target, "composite", preview), planar=True)
    lb, lc = bg.mean(axis=0), comp.mean(axis=0)
    del bg, comp
    diff = np.abs(lc - lb)[fp]
    full = 1.0  # linear composites are normalised so white-percentile luminance = 1
    share = float((diff <= 0.02 * full).mean())
    print(f"SC-001 |ΔL| ≤ 2 % of full scale: {share:.4%} of {fp.sum():,} pixels "
          f"(max |ΔL| {diff.max():.2e}) → {'PASS' if share >= 0.99 else 'FAIL'}")


def png_stats(path: Path, footprint: np.ndarray | None) -> tuple[float, float] | None:
    if not path.exists():
        return None
    img = np.asarray(Image.open(path), dtype=np.float32) / 255.0
    img = np.flipud(img)  # back to FITS row order
    region = footprint if footprint is not None and footprint.shape == img.shape[:2] else np.ones(img.shape[:2], bool)
    lum = img.mean(axis=2)[region]
    white = (img.min(axis=2) >= 254 / 255)[region]
    return float((lum < 0.05).mean()), float(white.mean())


def dark_and_white(target: Path, preview: int | None) -> None:
    suffix = "_preview" if preview and preview > 1 else ""
    _, fp, _ = layers.read_composite(layers.composite_path(target, "background", preview), planar=True)
    rows = {}
    for name in (f"composite{suffix}", f"background{suffix}", "composite_masked"):
        rows[name] = png_stats(target / f"{name}.png", fp)
    for name, st in rows.items():
        if st is None:
            print(f"        {name}.png: missing")
        else:
            print(f"        {name}.png: dark {st[0]:.2%}, clipped white {st[1]:.4%}")
    c, b = rows[f"composite{suffix}"], rows[f"background{suffix}"]
    if c and b:
        print(f"SC-002 dark: composite {c[0]:.2%} ≤ background {b[0]:.2%} + 1 pt → "
              f"{'PASS' if c[0] <= b[0] + 0.01 else 'FAIL'}")
        print(f"SC-003 white: composite {c[1]:.4%} ≤ background {b[1]:.4%} → "
              f"{'PASS' if c[1] <= b[1] + 1e-9 else 'FAIL'}")


def overlap_check(target: Path, filter_name: str, preview: int | None, ring: int = 1) -> None:
    reduce = preview if preview and preview > 1 else 8
    exps = fitsio.find_exposures(target)
    s = settings.load(target, exps)
    group = next((g for g in settings.filter_groups(exps, s) if g.name.lower() == filter_name.lower()), None)
    if group is None or len(group.stems) < 2:
        print(f"SC-004 {filter_name}: fewer than two files; nothing to check")
        return
    tiles = [layers.read_layer(layers.aligned_path(target, st), reduce) for st in group.stems]
    count = np.zeros(tiles[0].grid_shape, np.int16)
    total = np.zeros(tiles[0].grid_shape, np.float32)
    for t in tiles:
        fp = np.isfinite(t.data)
        count[t.box] += fp
        total[t.box] += np.where(fp, t.data, 0)
    if preview and preview > 1:
        merged = layers.read_layer(merge.merged_path(target, group.name, preview)).full_data()
    else:
        merged = layers.read_layer(merge.merged_path(target, group.name), reduce).full_data()
    overlap = (count >= 2) & np.isfinite(merged)
    single = (count == 1) & np.isfinite(merged)
    inner = overlap & ndimage.binary_dilation(single, iterations=ring)
    near = single & ndimage.binary_dilation(overlap, iterations=ring)
    if inner.sum() < 10 or near.sum() < 10:
        print(f"SC-004 {group.name}: overlap too small to measure")
        return
    overlap = inner
    m_over, m_near = float(np.median(merged[overlap])), float(np.median(merged[near]))
    s_over = float(np.median(total[overlap]))
    diff = abs(m_over / m_near - 1)
    print(f"SC-004 {group.name} ({len(group.stems)} files): median just inside overlaps {m_over:.4f} "
          f"vs just outside {m_near:.4f} ({diff:.1%}); a plain sum would give {s_over:.4f} "
          f"({abs(s_over / m_near - 1):.0%}) → {'PASS' if diff < 0.05 else 'FAIL'}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("target", type=Path)
    p.add_argument("--filter", default="F770W")
    p.add_argument("--preview", type=int)
    a = p.parse_args()
    luminance_agreement(a.target, a.preview)
    dark_and_white(a.target, a.preview)
    overlap_check(a.target, a.filter, a.preview)


if __name__ == "__main__":
    main()
