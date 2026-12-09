"""Filter colours for a target (Constitution v1.1.0, Principle I; research.md R15).

``rank`` (default): the filters present in the target, ordered by pivot wavelength, are spread
evenly over hue from blue (shortest) to red (longest). ``table``: the filter table's colours.
Both derive only from the filter table (Principle III).
"""

from __future__ import annotations

import colorsys
import math
from collections.abc import Iterable
from dataclasses import dataclass

from jwstcomp.filters import RGB, Filter

RANK = "rank"
TABLE = "table"
PALETTES = (RANK, TABLE)
DEFAULT_PALETTE = RANK

HUE_BLUE = 240.0  # degrees: shortest wavelength
HUE_RED = 0.0  # longest; stopping at red keeps magenta (ambiguous) out of the palette
SATURATION = 0.85  # MIRI overlay colours
BACKGROUND_SATURATION = 0.6  # NIRCam background: 0.85 made hot stars deep blue, field galaxies red
WHITE: RGB = (1.0, 1.0, 1.0)


def hue_colour(t: float, saturation: float = SATURATION) -> RGB:
    """Colour at position ``t`` (0 = blue, 1 = red), fixed saturation, full value."""
    t = min(max(t, 0.0), 1.0)
    hue = (HUE_BLUE + (HUE_RED - HUE_BLUE) * t) / 360.0
    r, g, b = colorsys.hsv_to_rgb(hue, saturation, 1.0)
    return (round(r, 4), round(g, 4), round(b, 4))


def _known(f: Filter) -> bool:
    return f.pivot_nm > 0


@dataclass(frozen=True)
class Palette:
    kind: str
    filters: tuple[Filter, ...]  # present in the target, known, by pivot wavelength
    span: tuple[float, float] = (0.0, 1.0)  # part of the blue (0) → red (1) scale used
    saturation: float = SATURATION

    @classmethod
    def for_filters(cls, present: Iterable[Filter], kind: str = DEFAULT_PALETTE,
                    span: tuple[float, float] = (0.0, 1.0),
                    saturation: float = SATURATION) -> Palette:
        if kind not in PALETTES:
            raise ValueError(f"unknown palette {kind!r}; valid: {', '.join(PALETTES)}")
        unique = {f.name: f for f in present if _known(f)}
        ordered = tuple(sorted(unique.values(), key=lambda f: (f.pivot_nm, f.name)))
        return cls(kind, ordered, (float(span[0]), float(span[1])), float(saturation))

    def position(self, f: Filter) -> float | None:
        """0–1 position of ``f`` on the blue→red scale, or None if it cannot be placed."""
        n = len(self.filters)
        if n < 2 or not _known(f):
            return None
        names = [x.name for x in self.filters]
        if f.name in names:
            return names.index(f.name) / (n - 1)
        # absent filter: interpolate log wavelength between the neighbouring ranks
        logs = [math.log(x.pivot_nm) for x in self.filters]
        x = math.log(f.pivot_nm)
        if x <= logs[0]:
            return 0.0
        if x >= logs[-1]:
            return 1.0
        i = max(j for j in range(n) if logs[j] <= x)
        frac = (x - logs[i]) / (logs[i + 1] - logs[i]) if logs[i + 1] > logs[i] else 0.0
        return (i + frac) / (n - 1)

    def colour(self, f: Filter) -> RGB:
        if self.kind == TABLE or not _known(f):
            return f.colour  # unknown filters keep the documented neutral grey
        t0, t1 = self.span
        if len(self.filters) < 2:
            return WHITE if self.span == (0.0, 1.0) else hue_colour((t0 + t1) / 2, self.saturation)
        return hue_colour(t0 + (t1 - t0) * self.position(f), self.saturation)

    def table(self) -> list[tuple[Filter, RGB]]:
        return [(f, self.colour(f)) for f in self.filters]
