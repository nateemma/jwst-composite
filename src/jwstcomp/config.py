"""Layer configs: loading, validation, legacy mapping and generation.

Schema: specs/001-pipeline-rework/contracts/layer-config.md. Every error in a target's
configs is collected and reported before any slow work starts (FR-015).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from jwstcomp import blend, colour, fitsio
from jwstcomp.palette import DEFAULT_PALETTE, PALETTES
from jwstcomp.filters import RGB

log = logging.getLogger(__name__)

DEFAULT_BLEND = "add"
DEFAULT_SOFT = 0.1
DEFAULT_WHITE_PERCENTILE = 99.8
DEFAULT_BLACK_PERCENTILE = 10.0
DEFAULT_GATE_THRESHOLD = 0.13
CROPS = ("nircam", "data", "none")
DEFAULT_CROP = "nircam"
CONFIG_GLOB = "config*.yaml"

# old name → (new mode, gate). "default_blend" counts once even if no layer uses it.
LEGACY_BLEND: dict[str, tuple[str, bool]] = {
    **{m: ("screen", False) for m in ("color", "color_mix", "color_ave", "hue", "hue_mix", "saturation")},
    "luminosity": ("normal", False),
    "custom_normal": ("normal", True),
    "custom_overlay": ("overlay", True),
    "custom_soft": ("soft_light", True),
    "custom_lighten": ("lighten", True),
    "custom_screen": ("screen", True),
    "dark_normal": ("normal", True),
    "dark_multiply": ("multiply", True),
    "dark_overlay": ("overlay", True),
    "dark_soft": ("soft_light", True),
}
REMOVED_BLEND = {"divide": "use 'subtract' or 'multiply'"}

TOP_KEYS = {"name", "default_blend", "stretch", "layers", "palette", "crop"}
STRETCH_KEYS = {"soft", "white_percentile", "black_percentile"}
LAYER_KEYS = {"file", "color", "colour", "map", "mask", "opacity", "blend", "gate",
              "mask_blacks", "gate_threshold"}


class ConfigError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class AlignedSource:
    stem: str

    def label(self) -> str:
        return self.stem


@dataclass(frozen=True)
class CompositeSource:
    name: str

    def label(self) -> str:
        return f"composite '{self.name}'"


@dataclass(frozen=True)
class LayerSpec:
    source: AlignedSource | CompositeSource
    colourise: bool
    colour: RGB | str | None  # RGB; a filter name (palette colour, resolved at render);
    # None = own filter's palette colour (aligned) / own RGB (composite)
    mask: bool
    opacity: float
    blend: str
    gate: bool
    gate_threshold: float


@dataclass(frozen=True)
class Stretch:
    soft: float = DEFAULT_SOFT
    white_percentile: float = DEFAULT_WHITE_PERCENTILE
    black_percentile: float = DEFAULT_BLACK_PERCENTILE


@dataclass
class CompositeConfig:
    name: str
    path: Path
    default_blend: str
    stretch: Stretch
    layers: list[LayerSpec]
    warnings: list[str] = field(default_factory=list)
    palette: str = DEFAULT_PALETTE
    crop: str = DEFAULT_CROP

    @property
    def dependencies(self) -> set[str]:
        return {l.source.name for l in self.layers if isinstance(l.source, CompositeSource)}

    @property
    def stems(self) -> set[str]:
        return {l.source.stem for l in self.layers if isinstance(l.source, AlignedSource)}


# ---- loading -----------------------------------------------------------------------


def _read_yaml(path: Path) -> dict:
    with open(path) as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ConfigError([f"{path.name}: expected a mapping at the top level"])
    return data


def _mode(value, where: str, errors: list[str], legacy: dict[str, int]) -> tuple[str, bool]:
    if value in blend.BLEND_MODES:
        return value, False
    if value in LEGACY_BLEND:
        legacy[value] = legacy.get(value, 0) + 1
        return LEGACY_BLEND[value]
    if value in REMOVED_BLEND:
        errors.append(f"{where}: blend '{value}' is no longer supported ({REMOVED_BLEND[value]})")
    else:
        errors.append(
            f"{where}: unknown blend '{value}'. Valid: {', '.join(sorted(blend.BLEND_MODES))}"
            f" (legacy names also accepted: {', '.join(sorted(LEGACY_BLEND))})"
        )
    return DEFAULT_BLEND, False


def _source(file: str, stems: set[str], composites: set[str]):
    f = file.strip()
    for suffix in ("_img.png", "_i2d.fits"):
        if f.endswith(suffix) and f[: -len(suffix)] in stems:
            return AlignedSource(f[: -len(suffix)])
    if f in stems:
        return AlignedSource(f)
    name = f[:-4] if f.endswith(".png") else f
    if name in composites:
        return CompositeSource(name)
    return None


def _number(value, where, key, lo, hi, errors, inclusive_lo=True) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(f"{where}: {key} must be a number, got {value!r}")
        return None
    ok = (value >= lo if inclusive_lo else value > lo) and value <= hi
    if not ok:
        errors.append(f"{where}: {key} {value} is outside {lo}–{hi}")
        return None
    return float(value)


def parse_config(
    data: dict, path: Path, stems: set[str], composites: set[str], filters_by_stem: dict
) -> tuple[CompositeConfig | None, list[str]]:
    """Validate one config's data. Returns (config or None, errors)."""
    errors: list[str] = []
    warnings: list[str] = []
    legacy: dict[str, int] = {}
    fname = path.name
    for key in sorted(set(data) - TOP_KEYS):
        errors.append(f"{fname}: unknown key '{key}'. Valid: {', '.join(sorted(TOP_KEYS))}")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append(f"{fname}: 'name' is required")
        name = path.stem

    default_blend, default_gate = _mode(
        data.get("default_blend", DEFAULT_BLEND), f"{fname}: default_blend", errors, legacy
    )

    stretch = Stretch()
    raw_stretch = data.get("stretch") or {}
    if not isinstance(raw_stretch, dict):
        errors.append(f"{fname}: stretch must be a mapping")
    else:
        for key in sorted(set(raw_stretch) - STRETCH_KEYS):
            errors.append(f"{fname}: stretch: unknown key '{key}'")
        soft = raw_stretch.get("soft", DEFAULT_SOFT)
        white = raw_stretch.get("white_percentile", DEFAULT_WHITE_PERCENTILE)
        black = raw_stretch.get("black_percentile", DEFAULT_BLACK_PERCENTILE)
        soft = _number(soft, f"{fname}: stretch", "soft", 0, 10, errors, inclusive_lo=False)
        white = _number(white, f"{fname}: stretch", "white_percentile", 50, 100, errors)
        black = _number(black, f"{fname}: stretch", "black_percentile", 0, 50, errors)
        if soft is not None and white is not None and black is not None:
            stretch = Stretch(soft, white, black)

    palette_kind = data.get("palette", DEFAULT_PALETTE)
    if palette_kind not in PALETTES:
        errors.append(f"{fname}: unknown palette {palette_kind!r}. Valid: {', '.join(PALETTES)}")
        palette_kind = DEFAULT_PALETTE
    crop = data.get("crop", DEFAULT_CROP)
    if crop not in CROPS:
        errors.append(f"{fname}: unknown crop {crop!r}. Valid: {', '.join(CROPS)}")
        crop = DEFAULT_CROP

    raw_layers = data.get("layers")
    if not isinstance(raw_layers, list) or not raw_layers:
        errors.append(f"{fname}: 'layers' must be a non-empty list")
        raw_layers = []

    specs: list[LayerSpec] = []
    for i, raw in enumerate(raw_layers, 1):
        where = f"{fname}: layer {i}"
        if not isinstance(raw, dict):
            errors.append(f"{where}: expected a mapping")
            continue
        for key in sorted(set(raw) - LAYER_KEYS):
            errors.append(f"{where}: unknown key '{key}'. Valid: {', '.join(sorted(LAYER_KEYS))}")
        file = raw.get("file")
        if not isinstance(file, str) or not file.strip():
            errors.append(f"{where}: 'file' is required")
            continue
        src = _source(file, stems, composites)
        if src is None:
            hint = ""
            if file.removesuffix(".png") in GENERATED_NAMES:
                hint = " (run the 'configs' step to generate it)"
            errors.append(
                f"{where}: source '{file}' not found (no exposure or composite of that name){hint}"
            )
            continue
        where = f"{fname}: layer {i} ({file})"

        if "map" in raw:
            legacy["key 'map'"] = legacy.get("key 'map'", 0) + 1
        if "colour" in raw and "map" in raw:
            errors.append(f"{where}: use 'colour' or 'map', not both")
        colour_value = raw.get("colour", raw.get("map"))
        if colour_value == "":
            colour_value = None
        default_filter = filters_by_stem.get(src.stem) if isinstance(src, AlignedSource) else None
        try:
            if colour_value is None:
                rgb = None
            else:
                rgb = colour.resolve_colour(colour_value, default_filter)
                if default_filter is not None and rgb == default_filter.name:
                    rgb = None  # its own filter: same as no override
        except ValueError as exc:
            errors.append(f"{where}: {exc}")
            rgb = None

        colourise = raw.get("color", isinstance(src, AlignedSource))
        if not isinstance(colourise, bool):
            errors.append(f"{where}: color must be true or false")
            colourise = True
        if isinstance(src, CompositeSource) and colour_value is None:
            colourise = False  # a composite keeps its own colours unless a colour is given

        mask = raw.get("mask", False)
        if not isinstance(mask, bool):
            errors.append(f"{where}: mask must be true or false")
            mask = False
        if mask and isinstance(src, CompositeSource):
            warnings.append(f"{where}: composites have no segmentation mask; 'mask' ignored")
            mask = False

        opacity = _number(raw.get("opacity", 1.0), where, "opacity", 0, 1, errors)
        mode, gate = _mode(raw.get("blend", default_blend), f"{where}: blend", errors, legacy)
        if "blend" not in raw:
            gate = gate or default_gate
        if "mask_blacks" in raw and "gate" in raw:
            errors.append(f"{where}: use 'gate' or 'mask_blacks', not both")
        explicit_gate = raw.get("gate", raw.get("mask_blacks"))
        if explicit_gate is not None:
            if not isinstance(explicit_gate, bool):
                errors.append(f"{where}: gate must be true or false")
            else:
                gate = gate or explicit_gate
        threshold = _number(
            raw.get("gate_threshold", DEFAULT_GATE_THRESHOLD), where, "gate_threshold", 0, 1, errors
        )
        specs.append(
            LayerSpec(src, colourise, rgb, mask, opacity or 0.0, mode, gate,
                      threshold if threshold is not None else DEFAULT_GATE_THRESHOLD)
        )

    for old, count in legacy.items():
        if old.startswith("key "):
            warnings.append(f"{fname}: legacy {old} ({count}×) read as 'colour'")
        else:
            new, gate = LEGACY_BLEND[old]
            warnings.append(f"{fname}: legacy blend '{old}' ({count}×) → '{new}'"
                            + (" with gate" if gate else ""))
    if errors:
        return None, errors
    return CompositeConfig(name.strip(), path, default_blend, stretch, specs, warnings,
                           palette_kind, crop), []


def config_paths(target: Path) -> list[Path]:
    return sorted(Path(target).glob(CONFIG_GLOB))


def load_target_configs(
    target: Path, exposures=None, pending: dict[Path, dict] | None = None
) -> list[CompositeConfig]:
    """Load and validate every config in a target. Raises ConfigError with all problems.

    ``pending`` holds configs that are about to be generated (path → data); they are
    validated together with the files on disk, without being written.
    """
    target = Path(target)
    exposures = exposures if exposures is not None else fitsio.find_exposures(target)
    stems = {e.stem for e in exposures}
    filters_by_stem = {e.stem: e.filter for e in exposures}
    raw: dict[Path, dict] = {}
    errors: list[str] = []
    for path in config_paths(target):
        try:
            raw[path] = _read_yaml(path)
        except yaml.YAMLError as exc:
            errors.append(f"{path.name}: invalid YAML: {exc}")
        except ConfigError as exc:
            errors.extend(exc.errors)
    for path, data in (pending or {}).items():
        raw[Path(path)] = data
    names: dict[str, Path] = {}
    for path, data in raw.items():
        n = data.get("name")
        if isinstance(n, str):
            if n.strip() in names:
                errors.append(f"{path.name}: name '{n}' is also used by {names[n.strip()].name}")
            names[n.strip()] = path
    configs = []
    for path, data in raw.items():
        cfg, errs = parse_config(data, path, stems, set(names), filters_by_stem)
        errors.extend(errs)
        if cfg:
            configs.append(cfg)
    if not errors:
        try:
            order_configs(configs)
        except ConfigError as exc:
            errors.extend(exc.errors)
    if errors:
        raise ConfigError(errors)
    return configs


def order_configs(configs: list[CompositeConfig]) -> list[CompositeConfig]:
    """Topological order: every config after the composites it uses."""
    by_name = {c.name: c for c in configs}
    ordered: list[CompositeConfig] = []
    state: dict[str, int] = {}  # 1 = visiting, 2 = done

    def visit(c: CompositeConfig, chain: list[str]):
        if state.get(c.name) == 2:
            return
        if state.get(c.name) == 1:
            raise ConfigError([f"composite dependency cycle: {' → '.join(chain + [c.name])}"])
        state[c.name] = 1
        for dep in sorted(c.dependencies):
            visit(by_name[dep], chain + [c.name])
        state[c.name] = 2
        ordered.append(c)

    for c in configs:
        visit(c, [])
    return ordered


# ---- generation --------------------------------------------------------------------

GENERATED_NAMES = {"nircam", "composite", "background"}
GENERATED_HEADER = "# Generated by jwstcomp. Edit freely: it is never overwritten without --force.\n"


def _layer(file, **kw) -> dict:
    return {"file": file, **kw}


def default_configs(target: Path, exposures) -> dict[str, dict]:
    """The four generated configs (contracts/layer-config.md)."""
    nircam = [e for e in exposures if e.instrument == "NIRCAM"]
    miri = [e for e in exposures if e.instrument == "MIRI"]
    out: dict[str, dict] = {}
    if nircam:
        out["config_nircam.yaml"] = {
            "name": "nircam",
            "default_blend": "add",
            "layers": [_layer(e.stem, mask=False) for e in nircam],
        }
    if exposures:
        out["config_composite.yaml"] = {
            "name": "composite",
            "default_blend": "add",
            "layers": [_layer(e.stem, mask=True) for e in exposures],
        }
    if nircam:
        out["config_background.yaml"] = {
            "name": "background",
            "default_blend": "screen",
            "layers": [_layer("nircam", blend="normal")]
            + [_layer(e.stem, mask=True, opacity=0.4) for e in nircam],
        }
    base = "background" if nircam else None
    layers = ([_layer(base, blend="normal")] if base else []) + [
        _layer(e.stem, mask=True, opacity=0.5) for e in miri
    ]
    if layers:
        out["config.yaml"] = {
            "name": f"{Path(target).resolve().name}_full_01",
            "default_blend": "screen",
            "layers": layers,
        }
    return out


def pending_configs(target: Path, exposures, force: bool = False) -> dict[Path, dict]:
    """Generated configs that would be written: missing ones, or all with ``force``."""
    target = Path(target)
    return {
        target / fname: data
        for fname, data in default_configs(target, exposures).items()
        if force or not (target / fname).exists()
    }


def write_configs(pending: dict[Path, dict]) -> list[Path]:
    for path, data in pending.items():
        text = GENERATED_HEADER + yaml.safe_dump(
            data, sort_keys=False, default_flow_style=None, width=100
        )
        Path(path).write_text(text)
    return list(pending)


def generate_configs(target: Path, exposures=None, force: bool = False) -> list[Path]:
    """Write generated configs that do not exist yet (or all of them with ``force``)."""
    exposures = exposures if exposures is not None else fitsio.find_exposures(target)
    return write_configs(pending_configs(target, exposures, force))
