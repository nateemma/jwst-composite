import numpy as np
import pytest

from jwstcomp.stretch import block_reduce, clip_scale


def test_clip_scale_maps_limits_to_0_and_1():
    data = np.array([-5.0, 2.0, 6.0, 10.0, 20.0])
    out = clip_scale(data, 2.0, 10.0)
    np.testing.assert_allclose(out, [0.0, 0.0, 0.5, 1.0, 1.0])
    assert out.dtype == np.float32


def test_clip_scale_with_nonzero_lower_limit_is_not_divided_by_upper():
    # the old code divided by vmax instead of (vmax - vmin): 10 would map to 0.8
    assert clip_scale(np.array([10.0]), 2.0, 10.0)[0] == pytest.approx(1.0)


def test_clip_scale_keeps_nan():
    out = clip_scale(np.array([np.nan, 1.0]), 0.0, 2.0)
    assert np.isnan(out[0]) and out[1] == pytest.approx(0.5)


def test_clip_scale_rejects_bad_limits():
    with pytest.raises(ValueError):
        clip_scale(np.ones(3), 1.0, 1.0)


def test_block_reduce_mean_and_nan_aware():
    a = np.arange(16, dtype=np.float32).reshape(4, 4)
    a[0, 0] = np.nan
    out = block_reduce(a, 2)
    assert out.shape == (2, 2)
    assert out[0, 0] == pytest.approx((1 + 4 + 5) / 3)
    assert out[1, 1] == pytest.approx((10 + 11 + 14 + 15) / 4)


def test_block_reduce_all_nan_block_stays_nan():
    a = np.full((2, 2), np.nan, dtype=np.float32)
    assert np.isnan(block_reduce(a, 2)[0, 0])


def test_block_reduce_rgb_and_uint8():
    rgb = np.ones((4, 6, 3), dtype=np.float32)
    assert block_reduce(rgb, 2).shape == (2, 3, 3)
    m = np.full((4, 4), 255, dtype=np.uint8)
    assert block_reduce(m, 2).dtype == np.uint8


def test_black_point_hides_faint_and_keeps_hue():
    from jwstcomp.stretch import lupton_asinh
    rng = np.random.default_rng(1)
    lum = rng.random((50, 50)).astype(np.float32)
    colour = np.array([0.2, 0.6, 1.0], dtype=np.float32)
    rgb = lum[..., None] * colour
    out = lupton_asinh(rgb, soft=0.1, white_percentile=99, black_percentile=20)
    faint = lum < np.percentile(lum, 19)
    assert np.all(out[faint] == 0)
    bright = out.max(axis=2) > 0.01
    ratios = out[bright] / out[bright].max(axis=1, keepdims=True)
    np.testing.assert_allclose(ratios, np.broadcast_to(colour / colour.max(), ratios.shape), atol=1e-5)


@pytest.mark.parametrize("flip", [True, False])
def test_display_uint8_matches_lupton(flip, monkeypatch):
    from jwstcomp import stretch
    monkeypatch.setattr(stretch, "DISPLAY_STRIP_ROWS", 7)  # many strips, odd sizes
    rng = np.random.default_rng(3)
    rgb = (rng.random((50, 40, 3)) ** 3).astype(np.float32)
    rgb[0, 0] = np.nan
    fp = np.ones((50, 40), bool); fp[:5] = False
    expected = stretch.lupton_asinh(rgb, fp, 0.1, 99, 10)
    expected = np.round(expected * 255).astype(np.uint8)
    if flip:
        expected = expected[::-1]
    for threads in (1, 4):
        planar = np.ascontiguousarray(np.moveaxis(rgb, 2, 0))
        got = stretch.display_uint8(planar, fp, 0.1, 99, 10, flip=flip, threads=threads)
        assert np.abs(got.astype(int) - expected.astype(int)).max() <= 1
