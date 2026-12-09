"""Optional per-target settings (``<target>/jwstcomp.yaml``) and filter groups.

Schema: specs/003-colour-balance/contracts/settings.md. Every problem is collected and
reported together before any slow work starts (Constitution Principle V).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from jwstcomp.filters import Filter
from jwstcomp.fitsio import I2D_SUFFIX, Exposure
from jwstcomp.palette import BACKGROUND_SATURATION, DEFAULT_PALETTE, PALETTES, Palette

SETTINGS_FILE = "jwstcomp.yaml"
LEGACY_CONFIG_GLOB = "config*.yaml"
CROPS = ("nircam", "data", "none")

DEFAULT_SOFT = 0.04
DEFAULT_WHITE_PERCENTILE = 99.8
DEFAULT_BLACK_PERCENTILE = 10.0
DEFAULT_HIGHLIGHTS = 0.5
DEFAULT_SATURATION = 1.6
DEFAULT_MIRI_STRENGTH = 1.5
DEFAULT_MIRI_THRESHOLD = 3.0
MAX_FILTER_WEIGHT = 5.0
MAX_SATURATION = 3.0
MAX_MIRI_STRENGTH = 5.0
MAX_MIRI_THRESHOLD = 10.0

TOP_KEYS = {"exclude", "filter_weight", "saturation", "miri_strength", "miri_threshold",
            "luminance", "stretch", "crop", "palette"}
LUMINANCES = ("short", "all")
SHORT_LUMINANCE_MAX_NM = 2500  # "short": background filters with pivot ≤ 2.5 µm (F090W–F200W)
RENAMED_KEYS = {"colour_strength": "saturation (background colour) or miri_strength",
                "colour_signal": "miri_threshold"}
STRETCH_KEYS = {"soft", "white_percentile", "black_percentile", "highlights"}


class SettingsError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class Stretch:
    soft: float = DEFAULT_SOFT
    white_percentile: float = DEFAULT_WHITE_PERCENTILE
    black_percentile: float = DEFAULT_BLACK_PERCENTILE
    highlights: float = DEFAULT_HIGHLIGHTS  # compression of bright regions: 1 = none, smaller = more


@dataclass(frozen=True)
class Settings:
    exclude: tuple[str, ...] = ()  # canonical stems and filter names
    filter_weight: dict[str, float] = field(default_factory=dict)  # canonical filter name → weight
    saturation: float = DEFAULT_SATURATION
    miri_strength: float = DEFAULT_MIRI_STRENGTH
    miri_threshold: float = DEFAULT_MIRI_THRESHOLD
    luminance: str = "all"
    stretch: Stretch = Stretch()
    crop: str = "nircam"
    palette: str = DEFAULT_PALETTE
    path: Path | None = None

    def image_key(self) -> str:
        """Everything except exclusions that changes the images (for the render fingerprint)."""
        weights = ",".join(f"{k}={v:g}" for k, v in sorted(self.filter_weight.items()))
        s = self.stretch
        return (f"w[{weights}];sat={self.saturation:g};miri={self.miri_strength:g},"
                f"{self.miri_threshold:g};lum={self.luminance};"
                f"stretch={s.soft:g},{s.white_percentile:g},{s.black_percentile:g},{s.highlights:g};"
                f"crop={self.crop};palette={self.palette}")


@dataclass(frozen=True)
class FilterGroup:
    """All non-excluded files of one filter."""

    filter: Filter
    stems: tuple[str, ...]
    weight: float = 1.0

    @property
    def name(self) -> str:
        return self.filter.name

    @property
    def instrument(self) -> str:
        return self.filter.instrument


def settings_path(target: Path) -> Path:
    return Path(target) / SETTINGS_FILE


def legacy_configs(target: Path) -> list[Path]:
    """Old per-file layer configs, which are no longer read."""
    return sorted(Path(target).glob(LEGACY_CONFIG_GLOB))


def _number(value, where: str, lo: float, hi: float, errors: list[str],
            inclusive_lo: bool = True) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(f"{where} must be a number, got {value!r}")
        return None
    if not ((value >= lo if inclusive_lo else value > lo) and value <= hi):
        errors.append(f"{where} {value} is outside {lo:g}–{hi:g}")
        return None
    return float(value)


def parse(data: dict, exposures: list[Exposure], name: str = SETTINGS_FILE) -> Settings:
    """Validate settings ``data`` against the target's exposures. Raises SettingsError."""
    errors: list[str] = []
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise SettingsError([f"{name}: expected a mapping at the top level"])
    for key in sorted(set(data) - TOP_KEYS):
        if key in RENAMED_KEYS:
            errors.append(f"{name}: '{key}' was replaced by {RENAMED_KEYS[key]}")
        else:
            errors.append(f"{name}: unknown key '{key}'. Valid: {', '.join(sorted(TOP_KEYS))}")

    stems = {e.stem.lower(): e.stem for e in exposures}
    filters = {e.filter.name.lower(): e.filter.name for e in exposures}

    exclude: list[str] = []
    raw = data.get("exclude", [])
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        errors.append(f"{name}: exclude must be a list of file stems or filter names")
        raw = []
    for item in raw:
        if not isinstance(item, str):
            errors.append(f"{name}: exclude: {item!r} is not a name")
            continue
        key = item.strip().lower().removesuffix(I2D_SUFFIX)
        if key in stems:
            exclude.append(stems[key])
        elif key in filters:
            exclude.append(filters[key])
        else:
            errors.append(f"{name}: exclude: '{item}' is not a file or filter of this target")

    weights: dict[str, float] = {}
    raw = data.get("filter_weight", {})
    if not isinstance(raw, dict):
        errors.append(f"{name}: filter_weight must be a mapping of filter → weight")
        raw = {}
    for f, w in raw.items():
        canonical = filters.get(str(f).strip().lower())
        if canonical is None:
            errors.append(f"{name}: filter_weight: '{f}' is not a filter of this target")
            continue
        value = _number(w, f"{name}: filter_weight {f}", 0, MAX_FILTER_WEIGHT, errors)
        if value is not None:
            weights[canonical] = value

    saturation = _number(data.get("saturation", DEFAULT_SATURATION), f"{name}: saturation",
                         0, MAX_SATURATION, errors)
    miri_strength = _number(data.get("miri_strength", DEFAULT_MIRI_STRENGTH),
                            f"{name}: miri_strength", 0, MAX_MIRI_STRENGTH, errors)
    miri_threshold = _number(data.get("miri_threshold", DEFAULT_MIRI_THRESHOLD),
                             f"{name}: miri_threshold", 0, MAX_MIRI_THRESHOLD, errors)

    stretch = Stretch()
    raw = data.get("stretch", {}) or {}
    if not isinstance(raw, dict):
        errors.append(f"{name}: stretch must be a mapping")
    else:
        for key in sorted(set(raw) - STRETCH_KEYS):
            errors.append(f"{name}: stretch: unknown key '{key}'. Valid: {', '.join(sorted(STRETCH_KEYS))}")
        soft = _number(raw.get("soft", DEFAULT_SOFT), f"{name}: stretch soft", 0, 10, errors,
                       inclusive_lo=False)
        white = _number(raw.get("white_percentile", DEFAULT_WHITE_PERCENTILE),
                        f"{name}: stretch white_percentile", 50, 100, errors)
        black = _number(raw.get("black_percentile", DEFAULT_BLACK_PERCENTILE),
                        f"{name}: stretch black_percentile", 0, 50, errors)
        highlights = _number(raw.get("highlights", DEFAULT_HIGHLIGHTS),
                             f"{name}: stretch highlights", 0.1, 1, errors)
        if None not in (soft, white, black, highlights):
            stretch = Stretch(soft, white, black, highlights)

    luminance = data.get("luminance", "all")
    if luminance not in LUMINANCES:
        errors.append(f"{name}: unknown luminance {luminance!r}. Valid: {', '.join(LUMINANCES)}")

    crop = data.get("crop", "nircam")
    if crop not in CROPS:
        errors.append(f"{name}: unknown crop {crop!r}. Valid: {', '.join(CROPS)}")
    palette = data.get("palette", DEFAULT_PALETTE)
    if palette not in PALETTES:
        errors.append(f"{name}: unknown palette {palette!r}. Valid: {', '.join(PALETTES)}")

    if errors:
        raise SettingsError(errors)
    return Settings(tuple(exclude), weights, saturation, miri_strength, miri_threshold, luminance,
                    stretch, crop, palette)


def load(target: Path, exposures: list[Exposure]) -> Settings:
    """The target's settings: defaults if it has no settings file. Raises SettingsError."""
    path = settings_path(target)
    if not path.exists():
        return Settings()
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise SettingsError([f"{path.name}: invalid YAML: {exc}"]) from None
    return dataclasses.replace(parse(data, exposures, path.name), path=path)


def filter_groups(exposures: list[Exposure], settings: Settings) -> list[FilterGroup]:
    """One group per filter with at least one non-excluded file, shortest wavelength first."""
    excluded = set(settings.exclude)
    by_filter: dict[str, list[Exposure]] = {}
    for e in exposures:
        if e.stem in excluded or e.filter.name in excluded:
            continue
        by_filter.setdefault(e.filter.name, []).append(e)
    groups = [
        FilterGroup(es[0].filter, tuple(sorted(e.stem for e in es)),
                    settings.filter_weight.get(name, 1.0))
        for name, es in by_filter.items()
    ]
    return sorted(groups, key=lambda g: (g.filter.pivot_nm, g.name))


MIRI_SPAN = (0.72, 1.0)  # MIRI emission is shown in warm colours (yellow → red)


def background_groups(groups: list[FilterGroup]) -> list[FilterGroup]:
    """NIRCam filters, or every filter if the target has no NIRCam data."""
    return [g for g in groups if g.instrument == "NIRCAM"] or list(groups)


def luminance_groups(groups: list[FilterGroup], settings: Settings) -> list[FilterGroup]:
    """The filters that set the brightness of both images: with ``luminance: short`` the
    background filters up to 2.5 µm (sharpest), else (or if there are none) all of them."""
    base = background_groups(groups)
    if settings.luminance == "short":
        short = [g for g in base if 0 < g.filter.pivot_nm <= SHORT_LUMINANCE_MAX_NM and g.weight > 0]
        if short:
            return short
    return base


def overlay_groups(groups: list[FilterGroup]) -> list[FilterGroup]:
    """The filters added on top of the background in the composite (MIRI)."""
    base = {g.name for g in background_groups(groups)}
    return [g for g in groups if g.name not in base]


def palette(groups: list[FilterGroup], settings: Settings) -> Palette:
    """Background palette: the background filters over the full blue → red scale (a weight
    of 0 keeps the filter's place)."""
    return Palette.for_filters([g.filter for g in background_groups(groups)], settings.palette,
                               saturation=BACKGROUND_SATURATION)


def overlay_palette(groups: list[FilterGroup], settings: Settings) -> Palette:
    """MIRI palette: the overlay filters by wavelength over the warm end of the scale."""
    return Palette.for_filters([g.filter for g in overlay_groups(groups)], settings.palette,
                               MIRI_SPAN)
