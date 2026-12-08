"""Colourising greyscale layers and resolving colour overrides.

A filter's contribution is ``intensity × colour``: brightness changes, hue and saturation
do not (Constitution Principle I).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import numpy as np

from jwstcomp import filters
from jwstcomp.filters import RGB, Filter

log = logging.getLogger(__name__)

WHITE: RGB = (1.0, 1.0, 1.0)


def _unit_max(c: Sequence[float]) -> RGB:
    m = max(c)
    return (c[0] / m, c[1] / m, c[2] / m)


NAMED_COLOURS: dict[str, RGB] = {
    # old "background" colormap mid-tone (0.45, 0.42, 0.50): a slightly blue grey
    "background": _unit_max((0.45, 0.42, 0.50)),
    # old "custom_cool" map: a pale cool blue
    "custom_cool": (0.55, 0.75, 1.0),
    "white": WHITE,
}


def luminance(rgb: np.ndarray) -> np.ndarray:
    """Mean of the three channels (the quantity the final stretch acts on)."""
    return np.asarray(rgb).mean(axis=-1)


def colourise(intensity: np.ndarray, colour: Sequence[float]) -> np.ndarray:
    """(H, W) intensity → (H, W, 3) RGB = intensity × colour. NaN becomes 0."""
    i = np.nan_to_num(np.asarray(intensity, dtype=np.float32), nan=0.0)
    return i[..., None] * np.asarray(colour, dtype=np.float32)


def resolve_colour(value, default: Filter | None) -> RGB | str | None:
    """Turn a config ``colour``/``map`` value into an RGB tuple or a filter name.

    ``None`` → ``None`` (use the layer's own filter colour from the palette).
    ``[r, g, b]`` or a named colour → RGB. A filter name → that filter's canonical name: its
    colour depends on the target's palette, so it is resolved at render time. Matplotlib
    colormap names from old configs are not hue-preserving: warn and return ``None``.
    """
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        if len(value) != 3 or not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in value):
            raise ValueError(f"colour {value!r} must be three numbers between 0 and 1")
        if max(value) <= 0:
            raise ValueError("colour must not be black")
        return (float(value[0]), float(value[1]), float(value[2]))
    if isinstance(value, str):
        key = value.strip()
        if key.lower() in NAMED_COLOURS:
            return NAMED_COLOURS[key.lower()]
        tokens = filters.filter_tokens(key)
        if tokens and tokens[0] in filters.FILTERS:
            return filters.FILTERS[tokens[0]].name
        if _is_matplotlib_name(key):
            log.warning(
                "colour map %r is not hue-preserving; using the filter colour instead", key
            )
            return None
    raise ValueError(
        f"unknown colour {value!r}: use a filter name, [r, g, b] or one of "
        f"{sorted(NAMED_COLOURS)}"
    )


_MATPLOTLIB_MAPS = {
    "afmhot", "hot", "gist_heat", "viridis", "plasma", "inferno", "magma", "cividis",
    "gray", "grey", "bone", "copper", "cool", "spring", "summer", "autumn", "winter",
    "jet", "rainbow", "turbo", "coolwarm", "cmrmap", "custom_hot", "all_filters",
}


def _is_matplotlib_name(name: str) -> bool:
    return name.lower().removesuffix("_r") in _MATPLOTLIB_MAPS


# ---- colour metrics (used by tests and tools) ----------------------------------------


def hue_deg(rgb: np.ndarray) -> np.ndarray:
    """HSV hue in degrees for (..., 3) RGB."""
    rgb = np.asarray(rgb, dtype=np.float64)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(axis=-1), rgb.min(axis=-1)
    d = mx - mn
    with np.errstate(divide="ignore", invalid="ignore"):
        h = np.where(
            mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)
        )
    return np.where(d > 0, h * 60.0, 0.0)


def hue_distance(a: np.ndarray, b) -> np.ndarray:
    d = np.abs(np.asarray(a) - np.asarray(b)) % 360
    return np.minimum(d, 360 - d)


def saturation(rgb: np.ndarray) -> np.ndarray:
    """HSV saturation for (..., 3) RGB."""
    rgb = np.asarray(rgb, dtype=np.float64)
    mx = rgb.max(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(mx > 0, (mx - rgb.min(axis=-1)) / mx, 0.0)
