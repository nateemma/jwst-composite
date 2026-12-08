from pathlib import Path

import pytest

from jwstcomp import config
from jwstcomp.config import AlignedSource, CompositeSource, ConfigError, parse_config
from jwstcomp.filters import FILTERS

STEMS = {"jw1_nircam_clear-f200w", "jw1_miri_f1130w"}
BY_STEM = {"jw1_nircam_clear-f200w": FILTERS["F200W"], "jw1_miri_f1130w": FILTERS["F1130W"]}
PATH = Path("config.yaml")


def parse(data, composites=("nircam", "background")):
    return parse_config(data, PATH, STEMS, set(composites), BY_STEM)


def ok(data, **kw):
    cfg, errs = parse(data, **kw)
    assert not errs, errs
    return cfg


def errors(data):
    cfg, errs = parse(data)
    assert cfg is None
    return "\n".join(errs)


@pytest.mark.parametrize("old, new, gate", [(k, *v) for k, v in config.LEGACY_BLEND.items()])
def test_every_legacy_blend_maps(old, new, gate):
    cfg = ok({"name": "x", "layers": [{"file": "jw1_miri_f1130w_img.png", "blend": old}]})
    assert cfg.layers[0].blend == new
    assert cfg.layers[0].gate is gate
    assert any(old in w for w in cfg.warnings)


def test_legacy_file_and_keys_resolve():
    cfg = ok({
        "name": "x", "default_blend": "hue_mix",
        "layers": [
            {"file": "background.png", "color": False, "mask": False, "opacity": 1.0,
             "mask_blacks": False, "blend": "normal"},
            {"file": "jw1_nircam_clear-f200w_img.png", "color": True, "mask": True,
             "opacity": 0.4, "mask_blacks": True, "blend": "custom_normal", "map": "F444W"},
        ],
    })
    first, second = cfg.layers
    assert first.source == CompositeSource("background") and first.colourise is False
    assert second.source == AlignedSource("jw1_nircam_clear-f200w")
    assert second.gate and second.mask and second.opacity == 0.4
    assert second.colour == "F444W"
    assert cfg.dependencies == {"background"}


def test_defaults():
    cfg = ok({"name": "x", "layers": [{"file": "jw1_miri_f1130w"}]})
    layer = cfg.layers[0]
    assert layer.blend == "add" and layer.opacity == 1.0 and layer.colourise and not layer.mask
    assert layer.colour is None  # = filter colour


def test_unknown_key_named_with_valid_keys():
    msg = errors({"name": "x", "layers": [{"file": "jw1_miri_f1130w", "opactiy": 0.5}]})
    assert "layer 1" in msg and "opactiy" in msg and "Valid:" in msg


def test_unknown_blend_lists_valid_modes():
    msg = errors({"name": "x", "layers": [{"file": "jw1_miri_f1130w", "blend": "scren"}]})
    assert "scren" in msg and "screen" in msg and "layer 1" in msg


def test_divide_removed_with_suggestion():
    assert "subtract" in errors({"name": "x", "layers": [{"file": "jw1_miri_f1130w", "blend": "divide"}]})


def test_opacity_out_of_range():
    assert "outside 0–1" in errors({"name": "x", "layers": [{"file": "jw1_miri_f1130w", "opacity": 1.5}]})


def test_missing_source_with_hint():
    msg = errors({"name": "x", "layers": [{"file": "composite.png"}]})
    assert "not found" in msg and "configs" in msg


def test_all_errors_collected():
    msg = errors({"name": "x", "extra": 1, "layers": [
        {"file": "nope.png"}, {"file": "jw1_miri_f1130w", "blend": "bad", "opacity": -1}]})
    assert msg.count("\n") >= 3


def test_bad_colour_and_matplotlib_map(caplog):
    assert "unknown colour" in errors({"name": "x", "layers": [{"file": "jw1_miri_f1130w", "colour": "plaid"}]})
    cfg = ok({"name": "x", "layers": [{"file": "jw1_miri_f1130w", "map": "afmhot"}]})
    assert cfg.layers[0].colour is None  # falls back to the filter colour


def test_mask_on_composite_ignored_with_warning():
    cfg = ok({"name": "x", "layers": [{"file": "nircam.png", "mask": True}]})
    assert cfg.layers[0].mask is False
    assert any("no segmentation mask" in w for w in cfg.warnings)


def test_stretch_validation():
    cfg = ok({"name": "x", "stretch": {"soft": 0.2, "white_percentile": 99}, "layers": [{"file": "jw1_miri_f1130w"}]})
    assert cfg.stretch.soft == 0.2 and cfg.stretch.black_percentile == config.DEFAULT_BLACK_PERCENTILE
    assert "black_percentile" in errors({"name": "x", "stretch": {"black_percentile": 80}, "layers": [{"file": "jw1_miri_f1130w"}]})
    assert "soft" in errors({"name": "x", "stretch": {"soft": 0}, "layers": [{"file": "jw1_miri_f1130w"}]})


def _write(tmp_path, fname, text):
    (tmp_path / fname).write_text(text)


def test_cycle_detected(tmp_path):
    _write(tmp_path, "config_a.yaml", "name: a\nlayers:\n- {file: b.png}\n")
    _write(tmp_path, "config_b.yaml", "name: b\nlayers:\n- {file: a.png}\n")
    with pytest.raises(ConfigError) as exc:
        config.load_target_configs(tmp_path, exposures=[])
    assert "cycle" in str(exc.value)


def test_duplicate_names(tmp_path):
    _write(tmp_path, "config_a.yaml", "name: same\nlayers:\n- {file: x}\n")
    _write(tmp_path, "config_b.yaml", "name: same\nlayers:\n- {file: x}\n")
    with pytest.raises(ConfigError) as exc:
        config.load_target_configs(tmp_path, exposures=[])
    assert "also used by" in str(exc.value)


def test_invalid_yaml_reported(tmp_path):
    _write(tmp_path, "config.yaml", "name: [unclosed\n")
    with pytest.raises(ConfigError) as exc:
        config.load_target_configs(tmp_path, exposures=[])
    assert "invalid YAML" in str(exc.value)


def test_palette_and_crop_keys():
    cfg = ok({"name": "x", "layers": [{"file": "jw1_miri_f1130w"}]})
    assert cfg.palette == "rank" and cfg.crop == "nircam"
    cfg = ok({"name": "x", "palette": "table", "crop": "none", "layers": [{"file": "jw1_miri_f1130w"}]})
    assert cfg.palette == "table" and cfg.crop == "none"
    msg = errors({"name": "x", "palette": "rainbow", "crop": "tight", "layers": [{"file": "jw1_miri_f1130w"}]})
    assert "rainbow" in msg and "rank, table" in msg and "tight" in msg and "nircam, data, none" in msg
