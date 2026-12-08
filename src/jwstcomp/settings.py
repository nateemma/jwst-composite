"""Optional per-target settings (``<target>/jwstcomp.yaml``) and filter groups.

Schema: specs/002-lrgb-tile-merge/contracts/settings.md. Every problem is collected and
reported together before any slow work starts (Constitution Principle V).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from jwstcomp.filters import Filter
from jwstcomp.fitsio import I2D_SUFFIX, Exposure
from jwstcomp.palette import DEFAULT_PALETTE, PALETTES, Palette

SETTINGS_FILE = "jwstcomp.yaml"
LEGACY_CONFIG_GLOB = "config*.yaml"
CROPS = ("nircam", "data", "none")

DEFAULT_SOFT = 0.1
DEFAULT_WHITE_PERCENTILE = 99.8
DEFAULT_BLACK_PERCENTILE = 10.0
DEFAULT_COLOUR_STRENGTH = 1.0
DEFAULT_COLOUR_SIGNAL = (50.0, 99.0)
MAX_FILTER_WEIGHT = 5.0
MAX_COLOUR_STRENGTH = 3.0

TOP_KEYS = {"exclude", "filter_weight", "colour_strength", "colour_signal", "stretch", "crop",
            "palette"}
STRETCH_KEYS = {"soft", "white_percentile", "black_percentile"}


class SettingsError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class Stretch:
    soft: float = DEFAULT_SOFT
    white_percentile: float = DEFAULT_WHITE_PERCENTILE
    black_percentile: float = DEFAULT_BLACK_PERCENTILE


@dataclass(frozen=True)
class Settings:
    exclude: tuple[str, ...] = ()  # canonical stems and filter names
    filter_weight: dict[str, float] = field(default_factory=dict)  # canonical filter name → weight
    colour_strength: float = DEFAULT_COLOUR_STRENGTH
    colour_signal: tuple[float, float] = DEFAULT_COLOUR_SIGNAL
    stretch: Stretch = Stretch()
    crop: str = "nircam"
    palette: str = DEFAULT_PALETTE
    path: Path | None = None

    def image_key(self) -> str:
        """Everything except exclusions that changes the images (for the render fingerprint)."""
        weights = ",".join(f"{k}={v:g}" for k, v in sorted(self.filter_weight.items()))
        s = self.stretch
        return (f"w[{weights}];strength={self.colour_strength:g};signal={self.colour_signal};"
                f"stretch={s.soft:g},{s.white_percentile:g},{s.black_percentile:g};"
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

    strength = _number(data.get("colour_strength", DEFAULT_COLOUR_STRENGTH),
                       f"{name}: colour_strength", 0, MAX_COLOUR_STRENGTH, errors)

    signal = data.get("colour_signal", list(DEFAULT_COLOUR_SIGNAL))
    signal_ok = None
    if not (isinstance(signal, (list, tuple)) and len(signal) == 2):
        errors.append(f"{name}: colour_signal must be [low, high] percentiles")
    else:
        lo = _number(signal[0], f"{name}: colour_signal low", 0, 100, errors)
        hi = _number(signal[1], f"{name}: colour_signal high", 0, 100, errors)
        if lo is not None and hi is not None:
            if lo >= hi:
                errors.append(f"{name}: colour_signal low ({lo:g}) must be below high ({hi:g})")
            else:
                signal_ok = (lo, hi)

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
        if None not in (soft, white, black):
            stretch = Stretch(soft, white, black)

    crop = data.get("crop", "nircam")
    if crop not in CROPS:
        errors.append(f"{name}: unknown crop {crop!r}. Valid: {', '.join(CROPS)}")
    palette = data.get("palette", DEFAULT_PALETTE)
    if palette not in PALETTES:
        errors.append(f"{name}: unknown palette {palette!r}. Valid: {', '.join(PALETTES)}")

    if errors:
        raise SettingsError(errors)
    return Settings(tuple(exclude), weights, strength, signal_ok, stretch, crop, palette)


def load(target: Path, exposures: list[Exposure]) -> Settings:
    """The target's settings: defaults if it has no settings file. Raises SettingsError."""
    path = settings_path(target)
    if not path.exists():
        return Settings()
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise SettingsError([f"{path.name}: invalid YAML: {exc}"]) from None
    s = parse(data, exposures, path.name)
    return Settings(s.exclude, s.filter_weight, s.colour_strength, s.colour_signal, s.stretch,
                    s.crop, s.palette, path)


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


def palette(groups: list[FilterGroup], settings: Settings) -> Palette:
    """Palette over every remaining filter (a weight of 0 keeps the filter's place)."""
    return Palette.for_filters([g.filter for g in groups], settings.palette)
