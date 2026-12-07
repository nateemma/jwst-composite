#!/usr/bin/env python
"""Measure how much of an image is "brown", and compare a before/after pair.

Brown (research.md R14): HSV hue 345–50° (red through orange), saturation 0.20–0.90,
value 0.05–0.50, i.e. dim, warm tones: maroon, rust and brown. Fractions are of non-black pixels (value ≥ 0.02).

    python tools/colour_report.py AFTER.png
    python tools/colour_report.py BEFORE.png AFTER.png --side-by-side out.png [--rotate-before 180]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
STRIDE = 4  # sample every 4th pixel in each direction: plenty for fractions


def load(path: Path, rotate: int = 0) -> Image.Image:
    img = Image.open(path).convert("RGB")
    return img.rotate(rotate, expand=True) if rotate else img


def hsv(arr: np.ndarray):
    rgb = arr.astype(np.float32) / 255.0
    mx, mn = rgb.max(axis=-1), rgb.min(axis=-1)
    d = mx - mn
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4))
        s = np.where(mx > 0, d / mx, 0.0)
    return np.where(d > 0, h * 60.0, 0.0), s, mx


def stats(img: Image.Image) -> dict:
    arr = np.asarray(img)[::STRIDE, ::STRIDE]
    h, s, v = hsv(arr)
    lit = v >= 0.02
    warm = (h >= 345) | (h <= 50)
    brown = lit & warm & (s >= 0.20) & (s <= 0.90) & (v >= 0.05) & (v <= 0.50)
    grey = lit & (s < 0.12)
    n = max(int(lit.sum()), 1)
    sat = s[lit]
    return {
        "lit_pixels": int(lit.sum()),
        "brown_fraction": float(brown.sum()) / n,
        "grey_fraction": float(grey.sum()) / n,
        "median_saturation": float(np.median(sat)) if sat.size else 0.0,
        "hue_histogram": np.histogram(h[lit & (s >= 0.12)], bins=12, range=(0, 360))[0],
    }


def thumbnail(img: Image.Image, width: int) -> Image.Image:
    return img.resize((width, max(1, round(img.height * width / img.width))), Image.Resampling.LANCZOS)


def print_stats(label: str, st: dict) -> None:
    hist = st["hue_histogram"]
    total = max(int(hist.sum()), 1)
    bins = " ".join(f"{i * 30:>3}°:{100 * c / total:4.1f}%" for i, c in enumerate(hist))
    print(f"{label}: brown {100 * st['brown_fraction']:.2f}%  grey {100 * st['grey_fraction']:.1f}%"
          f"  median saturation {st['median_saturation']:.2f}")
    print(f"  hue mix (saturated pixels): {bins}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("images", nargs="+", type=Path, help="one image, or BEFORE AFTER")
    p.add_argument("--side-by-side", type=Path, help="write a downscaled before|after image here")
    p.add_argument("--rotate-before", type=int, default=0, help="rotate BEFORE by this many degrees")
    p.add_argument("--width", type=int, default=1200, help="width of each panel in the side-by-side")
    args = p.parse_args(argv)
    if len(args.images) > 2:
        p.error("give one or two images")

    if len(args.images) == 1:
        print_stats(str(args.images[0]), stats(load(args.images[0])))
        return 0

    before = load(args.images[0], args.rotate_before)
    after = load(args.images[1])
    sb, sa = stats(before), stats(after)
    print_stats(f"before ({args.images[0]})", sb)
    print_stats(f"after  ({args.images[1]})", sa)
    if sb["brown_fraction"] > 0:
        change = 100 * (1 - sa["brown_fraction"] / sb["brown_fraction"])
        print(f"brown reduced by {change:.1f}%")
    if args.side_by_side:
        a, b = thumbnail(before, args.width), thumbnail(after, args.width)
        canvas = Image.new("RGB", (a.width + b.width + 10, max(a.height, b.height)), (255, 255, 255))
        canvas.paste(a, (0, 0))
        canvas.paste(b, (a.width + 10, 0))
        canvas.save(args.side_by_side)
        print(f"side-by-side written to {args.side_by_side}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
