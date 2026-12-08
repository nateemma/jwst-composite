"""LRGB combination properties (research.md R1–R3; Constitution VI)."""

import numpy as np
import pytest

from jwstcomp import lrgb
from jwstcomp.colour import hue_deg


def planes(rng, h=40, w=30, scale=1.0):
    return (rng.random((3, h, w)) * scale).astype(np.float32)


def test_output_luminance_equals_background():
    rng = np.random.default_rng(0)
    b, c = planes(rng), planes(rng, scale=5.0)
    lb = b.mean(axis=0)
    for strength in (0.0, 0.5, 1.0, 3.0):
        out = lrgb.combine(b.copy(), c.copy(), None, strength, (20, 80))
        np.testing.assert_allclose(out.mean(axis=0), lb, rtol=1e-5, atol=1e-7)


def test_no_colour_signal_leaves_background_unchanged():
    rng = np.random.default_rng(1)
    b = planes(rng)
    c = np.zeros_like(b)
    out = lrgb.combine(b.copy(), c, None, 1.0, (50, 99))
    np.testing.assert_array_equal(out, b)
    # colour outside its footprint is ignored too
    c = planes(rng)
    fp = np.zeros(b.shape[1:], bool)
    out = lrgb.combine(b.copy(), c, fp, 1.0, (50, 99))
    np.testing.assert_array_equal(out, b)


def test_strong_single_colour_takes_its_hue():
    b = np.full((3, 20, 20), 0.3, np.float32)  # grey background
    colour = np.array([1.0, 0.5, 0.1], np.float32)
    c = np.zeros_like(b)
    c[:, :, :10] = colour[:, None, None] * 0.01  # faint (below the low percentile)
    c[:, :, 10:] = colour[:, None, None] * 10.0  # strong
    out = lrgb.combine(b.copy(), c, None, 1.0, (10, 50))
    rgb = np.moveaxis(out, 0, 2)
    assert np.allclose(hue_deg(rgb[:, 15]), hue_deg(colour[None]), atol=0.5)
    np.testing.assert_allclose(rgb[:, 15] / rgb[:, 15].mean(axis=1, keepdims=True),
                               np.broadcast_to(colour / colour.mean(), (20, 3)), rtol=1e-5)
    np.testing.assert_allclose(rgb[:, 2], 0.3, rtol=1e-6)  # faint side: background colour


def test_chroma_gain_bounds_keep_hue_and_range():
    rng = np.random.default_rng(2)
    c = rng.random((3, 50, 50)).astype(np.float32) ** 3
    chroma = c / c.mean(axis=0)
    for s in (0.5, 1.0, 2.0, 3.0):
        k = lrgb.chroma_gain(chroma, s)
        assert (k <= s + 1e-6).all() and (k >= 0).all()
        out = 1 + k * (chroma - 1)
        assert out.min() >= -1e-5 and out.max() <= lrgb.MAX_CHROMA + 1e-5
        np.testing.assert_allclose(out.mean(axis=0), 1.0, rtol=1e-5)
        ok = (np.ptp(out, axis=0) > 1e-3) & (np.ptp(chroma, axis=0) > 1e-3)
        h1 = hue_deg(np.moveaxis(out, 0, 2))[ok]
        h0 = hue_deg(np.moveaxis(chroma, 0, 2))[ok]
        d = np.abs((h1 - h0 + 180) % 360 - 180)
        assert d.max() < 0.1
    assert (lrgb.chroma_gain(chroma, 1.0) == 1.0).all()  # s ≤ 1 never needs the bound


def test_strength_map_monotonic_and_limits():
    lum = np.linspace(-1, 3, 401, dtype=np.float32)
    w = lrgb.strength_map(lum, None, 0.5, 2.0)
    assert (np.diff(w) >= 0).all()
    assert (w[lum <= 0.5] == 0).all() and np.allclose(w[lum >= 2.0], 1.0)
    fp = lum > 1.0
    assert (lrgb.strength_map(lum, fp, 0.5, 2.0)[~fp] == 0).all()


def test_signal_limits_from_percentiles():
    lum = np.arange(1, 101, dtype=np.float32).reshape(10, 10)
    lo, hi = lrgb.signal_limits(lum, None, (50, 99))
    assert lo == pytest.approx(50.5) and hi == pytest.approx(99.01)
    lo, hi = lrgb.signal_limits(np.zeros((4, 4), np.float32), None, (50, 99))
    assert hi > lo


def test_deterministic_and_threading_independent():
    rng = np.random.default_rng(3)
    b, c = planes(rng, 700, 20), planes(rng, 700, 20, 3.0)  # several strips
    one = lrgb.combine(b.copy(), c.copy(), None, 1.2, (30, 95), threads=1)
    many = lrgb.combine(b.copy(), c.copy(), None, 1.2, (30, 95), threads=4)
    np.testing.assert_array_equal(one, many)
