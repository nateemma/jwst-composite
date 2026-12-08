"""Target settings (contracts/settings.md) and filter groups."""

from pathlib import Path

import pytest

from jwstcomp import filters, settings
from jwstcomp.fitsio import Exposure
from jwstcomp.settings import Settings, SettingsError


def exp(stem: str, fname: str, inst: str) -> Exposure:
    return Exposure(Path(f"{stem}_i2d.fits"), filters.lookup(fname, inst), stem)


EXPOSURES = [
    exp("a_nircam_f444w", "F444W", "NIRCAM"),
    exp("a_nircam_f200w", "F200W", "NIRCAM"),
    exp("t1_miri_f770w", "F770W", "MIRI"),
    exp("t2_miri_f770w", "F770W", "MIRI"),
    exp("t1_miri_f2100w", "F2100W", "MIRI"),
]


def test_defaults_without_file(tmp_path):
    s = settings.load(tmp_path, EXPOSURES)
    assert s == Settings()
    assert (s.saturation, s.miri_strength, s.miri_threshold) == (1.6, 1.5, 3.0)
    assert s.stretch.soft == 0.04 and s.crop == "nircam" and s.palette == "rank"


def test_every_key_parsed():
    s = settings.parse({
        "exclude": ["T1_MIRI_F770W_i2d.fits", "f2100w"],
        "filter_weight": {"f444w": 0.5, "F770W": 2},
        "saturation": 1.2,
        "miri_strength": 0.5,
        "miri_threshold": 2,
        "stretch": {"soft": 0.2, "white_percentile": 99.5, "black_percentile": 5, "highlights": 0.7},
        "crop": "data",
        "palette": "table",
    }, EXPOSURES)
    assert s.exclude == ("t1_miri_f770w", "F2100W")
    assert s.filter_weight == {"F444W": 0.5, "F770W": 2.0}
    assert (s.saturation, s.miri_strength, s.miri_threshold) == (1.2, 0.5, 2.0)
    assert s.stretch == settings.Stretch(0.2, 99.5, 5.0, 0.7)
    assert (s.crop, s.palette) == ("data", "table")


def test_all_errors_reported_together():
    with pytest.raises(SettingsError) as exc:
        settings.parse({
            "bogus": 1,
            "exclude": ["nope"],
            "filter_weight": {"F150W": 1, "F444W": 9},
            "saturation": -1,
            "miri_strength": 9,
            "colour_signal": [50, 99],
            "stretch": {"soft": 0, "gamma": 2},
            "crop": "square",
            "palette": "rainbow",
        }, EXPOSURES)
    text = "\n".join(exc.value.errors)
    for fragment in ("unknown key 'bogus'", "'nope' is not a file or filter",
                     "'F150W' is not a filter", "filter_weight F444W 9", "saturation -1",
                     "miri_strength 9", "'colour_signal' was replaced by miri_threshold", "stretch soft 0", "unknown key 'gamma'",
                     "unknown crop", "unknown palette"):
        assert fragment in text, fragment
    assert len(exc.value.errors) == 11


def test_invalid_yaml_and_non_mapping(tmp_path):
    (tmp_path / "jwstcomp.yaml").write_text("exclude: [\n")
    with pytest.raises(SettingsError, match="invalid YAML"):
        settings.load(tmp_path, EXPOSURES)
    (tmp_path / "jwstcomp.yaml").write_text("- a\n- b\n")
    with pytest.raises(SettingsError, match="mapping"):
        settings.load(tmp_path, EXPOSURES)


def test_load_records_path(tmp_path):
    (tmp_path / "jwstcomp.yaml").write_text("saturation: 0.5\n")
    s = settings.load(tmp_path, EXPOSURES)
    assert s.path == tmp_path / "jwstcomp.yaml" and s.saturation == 0.5


def test_groups_sorted_by_wavelength_and_exclusions():
    groups = settings.filter_groups(EXPOSURES, Settings())
    assert [g.name for g in groups] == ["F200W", "F444W", "F770W", "F2100W"]
    assert groups[2].stems == ("t1_miri_f770w", "t2_miri_f770w")
    s = settings.parse({"exclude": ["t1_miri_f770w", "F2100W"], "filter_weight": {"F200W": 0.3}},
                       EXPOSURES)
    groups = settings.filter_groups(EXPOSURES, s)
    assert [g.name for g in groups] == ["F200W", "F444W", "F770W"]
    assert groups[2].stems == ("t2_miri_f770w",)
    assert groups[0].weight == 0.3 and groups[1].weight == 1.0


def test_zero_weight_keeps_palette_position():
    s0 = settings.parse({"filter_weight": {"F444W": 0}}, EXPOSURES)
    p0 = settings.palette(settings.filter_groups(EXPOSURES, s0), s0)
    p1 = settings.palette(settings.filter_groups(EXPOSURES, Settings()), Settings())
    assert p0 == p1
    excluded = settings.parse({"exclude": ["F444W"]}, EXPOSURES)
    pe = settings.palette(settings.filter_groups(EXPOSURES, excluded), excluded)
    assert len(pe.filters) == len(p1.filters) - 1


def test_image_key_ignores_exclusions_only():
    a = settings.parse({"exclude": ["F2100W"]}, EXPOSURES)
    assert a.image_key() == Settings().image_key()
    b = settings.parse({"filter_weight": {"F770W": 0.5}}, EXPOSURES)
    assert b.image_key() != Settings().image_key()


def test_legacy_config_detection(tmp_path):
    assert settings.legacy_configs(tmp_path) == []
    (tmp_path / "config.yaml").write_text("name: x\n")
    (tmp_path / "config_nircam.yaml").write_text("name: y\n")
    (tmp_path / "jwstcomp.yaml").write_text("{}\n")
    assert [p.name for p in settings.legacy_configs(tmp_path)] == ["config.yaml", "config_nircam.yaml"]


def test_luminance_option(tmp_path):
    s = settings.parse({"luminance": "short"}, [])
    assert s.luminance == "short"
    assert settings.Settings().luminance == "all"
    with pytest.raises(settings.SettingsError, match="luminance"):
        settings.parse({"luminance": "bright"}, [])
