import numpy as np
import pytest

from jwstcomp.blend import BLEND_MODES, apply_layer, gate_mask
from jwstcomp.colour import saturation

B = np.array([[[0.2, 0.4, 0.6]]], dtype=np.float32)
S = np.array([[[0.5, 0.5, 0.1]]], dtype=np.float32)


@pytest.mark.parametrize(
    "mode, expected",
    [
        ("add", [0.7, 0.9, 0.7]),
        ("screen", [0.6, 0.7, 0.64]),
        ("normal", [0.5, 0.5, 0.1]),
        ("lighten", [0.5, 0.5, 0.6]),
        ("darken", [0.2, 0.4, 0.1]),
        ("multiply", [0.1, 0.2, 0.06]),
        ("subtract", [0.0, 0.0, 0.5]),
        ("overlay", [0.2, 0.4, 0.28]),
    ],
)
def test_mode_formulas_at_full_alpha(mode, expected):
    out = apply_layer(B.copy(), S, np.ones((1, 1), np.float32), mode)
    np.testing.assert_allclose(out[0, 0], expected, atol=1e-6)


def test_soft_light_is_identity_for_mid_grey_layer():
    out = apply_layer(B.copy(), np.full_like(B, 0.5), np.ones((1, 1), np.float32), "soft_light")
    np.testing.assert_allclose(out, B, atol=1e-6)


@pytest.mark.parametrize("mode", sorted(BLEND_MODES))
def test_alpha_zero_leaves_base_and_alpha_interpolates(mode):
    base = B.copy()
    out0 = apply_layer(base.copy(), S, np.zeros((1, 1), np.float32), mode)
    np.testing.assert_allclose(out0, B)
    full = apply_layer(base.copy(), S, np.ones((1, 1), np.float32), mode)
    half = apply_layer(base.copy(), S, np.full((1, 1), 0.5, np.float32), mode)
    np.testing.assert_allclose(half, B + 0.5 * (full - B), atol=1e-6)


@pytest.mark.parametrize("mode", ["add", "screen", "lighten"])
def test_brightening_modes_never_darken(mode):
    rng = np.random.default_rng(1)
    base = rng.random((20, 20, 3)).astype(np.float32) * 1.5
    layer = rng.random((20, 20, 3)).astype(np.float32)
    out = apply_layer(base.copy(), layer, rng.random((20, 20)).astype(np.float32), mode)
    assert np.all(out >= base - 1e-6)


def test_blue_over_orange_screen_is_not_muddy():
    """Acceptance scenario 5: complementary colours must not average into brown/grey."""
    orange = np.array([[[0.99, 0.49, 0.10]]], dtype=np.float32) * 0.6
    blue = np.array([[[0.30, 0.45, 1.00]]], dtype=np.float32) * 0.6
    out = apply_layer(orange.copy(), blue, np.full((1, 1), 0.5, np.float32), "screen")
    brightness = lambda c: c.max()
    assert brightness(out) >= min(brightness(orange), brightness(blue))
    # the old RGB interpolation ("normal" at 50%) is darker and greyer than both inputs
    lerp = apply_layer(orange.copy(), blue, np.full((1, 1), 0.5, np.float32), "normal")
    assert saturation(lerp[0, 0]) < min(saturation(orange[0, 0]), saturation(blue[0, 0]))
    assert saturation(out[0, 0]) > saturation(lerp[0, 0])


def test_gate_mask_requires_both_bright():
    base = np.zeros((1, 4, 3), np.float32)
    base[0, :, :] = [[0.0] * 3, [1.0] * 3, [1.0] * 3, [0.05] * 3]
    level = np.array([[1.0, 0.0, 1.0, 1.0]], np.float32)
    g = gate_mask(base, level, 0.13)
    assert g.tolist() == [[False, False, True, False]]


def test_unknown_mode_raises():
    with pytest.raises(KeyError):
        apply_layer(B.copy(), S, np.ones((1, 1), np.float32), "color_mix")
