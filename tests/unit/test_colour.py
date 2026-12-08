"""Colour-preservation properties (Constitution Principle I, SC-001)."""

import numpy as np
import pytest

from jwstcomp.colour import colourise, hue_deg, hue_distance, luminance, resolve_colour
from jwstcomp.filters import FILTERS
from jwstcomp.stretch import lupton_asinh

RAMP = np.geomspace(1e-4, 1.0, 400, dtype=np.float32).reshape(20, 20)


@pytest.mark.parametrize("name", sorted(FILTERS))
def test_colourise_keeps_hue_at_every_intensity(name):
    colour = FILTERS[name].colour
    rgb = colourise(RAMP, colour)
    target = hue_deg(np.array(colour))
    assert np.all(hue_distance(hue_deg(rgb), target) < 0.5)


def test_colourise_treats_nan_as_zero():
    rgb = colourise(np.array([[np.nan, 0.5]], dtype=np.float32), (1.0, 0.5, 0.0))
    assert rgb[0, 0].tolist() == [0, 0, 0]
    np.testing.assert_allclose(rgb[0, 1], [0.5, 0.25, 0.0])


def test_lupton_preserves_channel_ratios_and_bounds():
    rng = np.random.default_rng(0)
    rgb = rng.random((30, 30, 3)).astype(np.float32) * rng.random((30, 30, 1)).astype(np.float32) * 5
    out = lupton_asinh(rgb, soft=0.05)
    assert out.max() <= 1.0 + 1e-6 and out.min() >= 0
    nz = rgb.max(axis=2) > 1e-3
    ratio_in = rgb[nz] / rgb[nz].max(axis=1, keepdims=True)
    ratio_out = out[nz] / out[nz].max(axis=1, keepdims=True)
    np.testing.assert_allclose(ratio_out, ratio_in, atol=1e-4)


def test_lupton_brightens_faint_signal_monotonically():
    lum = np.linspace(0, 1, 50, dtype=np.float32)
    rgb = np.stack([lum] * 3, axis=-1)[None]
    out = lupton_asinh(rgb, soft=0.05, white_percentile=100)[0, :, 0]
    assert np.all(np.diff(out) >= 0)
    assert out[5] > lum[5]  # faint values are lifted


@pytest.mark.parametrize("name", sorted(FILTERS))
def test_filter_on_black_keeps_hue_after_stretch_and_8bit(name):
    """SC-001: an isolated filter layer on black stays within 5° of its table hue."""
    colour = FILTERS[name].colour
    display = lupton_asinh(colourise(RAMP, colour), soft=0.05)
    out8 = np.round(display * 255).astype(np.uint8).astype(np.float32) / 255
    visible = out8.max(axis=2) >= 0.1  # above the 8-bit noise floor
    assert visible.sum() > 100
    err = hue_distance(hue_deg(out8[visible]), hue_deg(np.array(colour)))
    assert err.max() < 5.0


def test_luminance_is_channel_mean():
    assert luminance(np.array([[0.3, 0.6, 0.9]])) == pytest.approx(0.6)


def test_resolve_colour_variants(caplog):
    f = FILTERS["F200W"]
    assert resolve_colour(None, f) is None  # own filter's palette colour, chosen at render
    assert resolve_colour("F444W", f) == "F444W"  # palette colour of F444W, chosen at render
    assert resolve_colour("clear-f444w", f) == "F444W"
    assert resolve_colour([0.1, 0.2, 0.3], f) == (0.1, 0.2, 0.3)
    bg = resolve_colour("background", f)
    assert max(bg) == pytest.approx(1.0)
    assert resolve_colour("afmhot", f) is None  # not hue-preserving → own filter colour
    assert "not hue-preserving" in caplog.text


def test_resolve_colour_rejects_bad_values():
    with pytest.raises(ValueError):
        resolve_colour([1.5, 0, 0], FILTERS["F200W"])
    with pytest.raises(ValueError):
        resolve_colour("no-such-colour", FILTERS["F200W"])
