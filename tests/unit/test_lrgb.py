import pytest
import numpy as np

from jwstcomp import lrgb
from jwstcomp.colour import hue_deg, hue_distance


def planar(rgb, shape=(16, 20)):
    return np.stack([np.full(shape, v, np.float32) for v in rgb])


def test_balance_makes_channel_levels_equal():
    rng = np.random.default_rng(0)
    p = rng.random((3, 50, 60)).astype(np.float32) * np.array([0.2, 1.0, 0.5], np.float32)[:, None, None]
    f = lrgb.balance_factors(p, None)
    lrgb.scale_channels(p, f)
    levels = [np.percentile(p[c], 95) for c in range(3)]
    np.testing.assert_allclose(levels, np.mean(levels), rtol=1e-3)


def test_balance_ignores_empty_channel():
    p = planar((0.0, 0.4, 0.8))
    f = lrgb.balance_factors(p, None)
    assert f[0] == 1.0 and abs(f[1] * 0.4 - f[2] * 0.8) < 1e-6


def test_saturate_keeps_luminance_and_hue():
    p = planar((0.3, 0.2, 0.1))
    before_l, before_h = p.mean(axis=0).copy(), hue_deg(np.moveaxis(p, 0, -1)[0, 0])
    lrgb.saturate(p, 1.8, fade=None)
    np.testing.assert_allclose(p.mean(axis=0), before_l, rtol=1e-6)
    assert hue_distance(hue_deg(np.moveaxis(p, 0, -1)[0, 0]), before_h) < 0.01
    assert p[0, 0, 0] - p[2, 0, 0] > 0.2 * 1.8 - 1e-6  # more saturated


def test_saturate_fades_in_highlights():
    dim, bright = planar((0.15, 0.1, 0.05)), planar((1.5, 1.0, 0.5))
    lrgb.saturate(dim, 2.0)
    lrgb.saturate(bright, 2.0)
    spread = lambda p: (p[0] - p[2]).mean() / p.mean()
    assert abs(spread(dim) - 2 * (0.1 / 0.1)) < 1e-5  # full gain at low luminance (0.1)
    assert abs(spread(bright) - 1.0) < 1e-5  # gain 1 at luminance ≥ 1


def test_saturate_limited_instead_of_clipping():
    p = planar((0.5, 0.3, 0.1))
    hue = hue_deg(np.array([0.5, 0.3, 0.1]))
    lrgb.saturate(p, 3.0, fade=None)  # full factor would make blue −0.3
    px = np.moveaxis(p, 0, -1)[0, 0]
    assert px.min() >= 0 and abs(px[2]) < 1e-6
    np.testing.assert_allclose(px.mean(), 0.3, rtol=1e-6)
    assert hue_distance(hue_deg(px), hue) < 0.01


def test_sky_level_ignores_sources():
    rng = np.random.default_rng(1)
    v = (0.2 + 0.01 * rng.standard_normal(100_000)).astype(np.float32)
    v[:3000] += 5.0  # bright sources
    sky, noise = lrgb.sky_level(v)
    assert abs(sky - 0.2) < 0.001 and abs(noise - 0.01) < 0.001


def test_emission_zero_on_sky_full_above_threshold_monotonic():
    sky, noise, n = 0.2, 0.01, 3.0
    v = np.array([np.nan, 0.1, 0.2, 0.2 + 0.5 * n * noise, 0.2 + 1.0 * n * noise,
                  0.2 + 1.5 * n * noise, 1.0], np.float32)
    e = lrgb.emission(v, sky, noise, n)
    assert e[0] == 0 and e[1] == 0 and e[2] == 0 and e[3] < 1e-9
    assert 0 < e[4] < v[4] - sky
    np.testing.assert_allclose(e[5:], v[5:] - sky, rtol=1e-5)
    assert (np.diff(e[1:]) >= 0).all()


def test_overlay_keeps_background_luminance():
    rng = np.random.default_rng(2)
    b = rng.random((3, 30, 40)).astype(np.float32)
    m = (rng.random((3, 30, 40)) * (rng.random((30, 40)) > 0.5)).astype(np.float32)
    lb = b.mean(axis=0).copy()
    lrgb.overlay(b, m)
    np.testing.assert_allclose(b.mean(axis=0), lb, rtol=1e-5, atol=1e-7)


def test_overlay_without_miri_is_unchanged_and_strong_miri_takes_its_hue():
    b = planar((0.2, 0.2, 0.2))
    out = lrgb.overlay(b.copy(), np.zeros_like(b))
    np.testing.assert_array_equal(out, b)
    red = planar((100.0, 10.0, 0.0))
    out = lrgb.overlay(b.copy(), red)
    assert hue_distance(hue_deg(np.moveaxis(out, 0, -1)[0, 0]), hue_deg(np.array([100.0, 10.0, 0.0]))) < 1
    np.testing.assert_allclose(out.mean(axis=0), 0.2, rtol=1e-5)


def test_match_gain_equalises_levels():
    b = planar((0.4, 0.4, 0.4))
    m = planar((0.1, 0.1, 0.1))
    both = np.ones(b.shape[1:], bool)
    assert abs(lrgb.match_gain(b, m, both) - 4.0) < 1e-5
    assert lrgb.match_gain(b, np.zeros_like(m), both) == 1.0


def test_deterministic_and_threading_independent():
    rng = np.random.default_rng(3)
    b = rng.random((3, 1100, 30)).astype(np.float32)
    m = rng.random((3, 1100, 30)).astype(np.float32)
    one = lrgb.overlay(lrgb.saturate(b.copy(), 1.6, threads=1), m.copy(), threads=1)
    many = lrgb.overlay(lrgb.saturate(b.copy(), 1.6, threads=4), m.copy(), threads=4)
    np.testing.assert_array_equal(one, many)


def test_overlay_fade_returns_bright_cores_to_background_colour():
    grey_dim, grey_bright = planar((0.1, 0.1, 0.1)), planar((2.0, 2.0, 2.0))
    red = planar((5.0, 0.5, 0.0))
    dim = lrgb.overlay(grey_dim.copy(), red.copy(), fade=(0.3, 1.0))
    bright = lrgb.overlay(grey_bright.copy(), red.copy(), fade=(0.3, 1.0))
    assert dim[0, 0, 0] > 2 * dim[2, 0, 0]  # faint: MIRI colour
    np.testing.assert_allclose(bright, grey_bright, rtol=1e-6)  # bright core: background colour
    np.testing.assert_allclose(dim.mean(axis=0), 0.1, rtol=1e-5)
    half = lrgb.overlay(grey_bright.copy(), red.copy(), fade=(0.3, 1.0, 0.7))
    assert half[0, 0, 0] > half[2, 0, 0] and np.allclose(half.mean(axis=0), 2.0, rtol=1e-5)



def test_overlay_fade_sees_half_compressed_brightness():
    # L_B 0.25 after compression by 1/16: 1.0 before (full fade), 0.25 after (no fade);
    # the fade sees 0.25 / (1/16)^0.5 = 1.0 → background colour.
    grey = planar((0.25, 0.25, 0.25))
    red = planar((5.0, 0.5, 0.0))
    comp = np.full(grey.shape[1:], 1 / 16, dtype=np.float32)
    out = lrgb.overlay(grey.copy(), red.copy(), fade=(0.3, 1.0), compression=comp)
    np.testing.assert_allclose(out, grey, rtol=1e-5)
    # compressed by 1/4: the fade sees 0.5, part way → some MIRI colour, luminance kept
    comp[:] = 0.25
    part = lrgb.overlay(grey.copy(), red.copy(), fade=(0.3, 1.0), compression=comp)
    assert part[0, 0, 0] > part[2, 0, 0] + 0.05
    np.testing.assert_allclose(part.mean(axis=0), 0.25, rtol=1e-5)

def test_compress_highlights_lowers_bright_regions_keeps_detail_and_hue():
    y, x = np.mgrid[0:200, 0:200]
    core = 3.0 * np.exp(-((y - 100) ** 2 + (x - 100) ** 2) / (2 * 30.0 ** 2))
    lum = (0.05 + core + 0.2 * ((x // 4) % 2)).astype(np.float32)  # core + fine stripes
    p = np.stack([lum * 1.2, lum * 1.0, lum * 0.8])
    before = p.copy()
    f = lrgb.compress_highlights(p, knee=0.2, sigma_px=16)
    assert f is not None and f.shape == lum.shape
    assert p[:, 100, 100].mean() < 0.6 * before[:, 100, 100].mean()  # core lowered
    np.testing.assert_allclose(p[:, 5, 5], before[:, 5, 5], rtol=1e-4)  # faint sky untouched
    ratio = p[1] / before[1]
    np.testing.assert_allclose(p[0] / before[0], ratio, rtol=1e-5)  # same factor for all channels
    contrast = lambda a: (a.max() - a.min()) / a.mean()
    assert abs(contrast(p[1, 100, 96:104]) / contrast(before[1, 100, 96:104]) - 1) < 0.1  # fine detail kept


def test_compress_highlights_noop_below_knee():
    p = planar((0.1, 0.1, 0.1))
    assert lrgb.compress_highlights(p, knee=0.2, sigma_px=8) is None
    np.testing.assert_array_equal(p, planar((0.1, 0.1, 0.1)))


def test_replace_luminance_keeps_colour_takes_brightness():
    p = np.stack([np.full((4, 4), v, np.float32) for v in (0.6, 0.3, 0.3)])
    lum = np.full((4, 4), 2.0, np.float32); lum[0, 0] = 4.0
    fp = np.ones((4, 4), bool)
    lrgb.replace_luminance(p, fp, lum, fp)
    np.testing.assert_allclose(p[0] / p[1], 2.0, rtol=1e-5)  # colour kept
    assert p[:, 0, 0].mean() > 1.5 * p[:, 1, 1].mean()  # brightness from lum


def test_multiscale_compression_shrinks_compact_core_but_not_stars():
    y, x = np.mgrid[0:256, 0:256]
    r2 = (y - 128) ** 2 + (x - 128) ** 2
    core = 0.1 + 20.0 * np.exp(-r2 / (2 * 12.0 ** 2))  # compact bright nucleus, σ 12 px
    star = 3.0 * np.exp(-((y - 40) ** 2 + (x - 40) ** 2) / (2 * 0.8 ** 2))  # point source
    lum = (core + star).astype(np.float32)
    one = np.stack([lum] * 3)
    multi = one.copy()
    lrgb.compress_highlights(one, sigma_px=128.0)
    f = lrgb.compress_highlights_multiscale(multi)
    assert f is not None and f.shape == lum.shape
    assert multi[0, 128, 128] < 0.5 * one[0, 128, 128]  # nucleus compressed much more
    assert multi[0, 40, 40] == pytest.approx(one[0, 40, 40], rel=0.05)  # star kept
    np.testing.assert_allclose(multi[0] / multi[2], 1.0, rtol=1e-5)  # hue kept


def test_flat_plateau_marks_filled_holes_only():
    y, x = np.mgrid[0:60, 0:60]
    data = (2.0 * np.exp(-((y - 30) ** 2 + (x - 30) ** 2) / 50.0)).astype(np.float32)
    data[27:34, 27:34] = 1.7  # filled saturated hole
    data[5:8, 5:8] = 0.3  # flat but faint
    flat = lrgb.flat_plateau(data)
    assert flat[30, 30] and flat[28:33, 28:33].all()
    assert not flat[5:8, 5:8].any() and not flat[40, 40] and not flat[30, 36]


def test_neutralise_plateaus_removes_core_colour_keeps_luminance_and_far_colour():
    p = np.zeros((3, 80, 80), dtype=np.float32)
    p[0], p[1], p[2] = 0.8, 0.5, 0.2  # orange everywhere
    p[2, 38:43, 38:43] = 3.0  # blue dot: one filter's real peak inside another's plateau
    plateaus = np.zeros((80, 80), dtype=bool)
    plateaus[37:44, 37:44] = True
    lum_before = p.mean(axis=0)
    assert lrgb.neutralise_plateaus(p, plateaus) == 1
    np.testing.assert_allclose(p[:, 40, 40], lum_before[40, 40], rtol=1e-6)  # core: neutral
    ring = p[:, 46, 40]  # just outside the plateau: mostly neutral
    assert ring.max() - ring.min() < 0.25 * (0.8 - 0.2)
    edge = [p[:, 40, x].max() - p[:, 40, x].min() for x in range(44, 70)]
    assert all(a <= b + 1e-6 for a, b in zip(edge, edge[1:]))  # colour returns smoothly
    np.testing.assert_allclose(p[:, 5, 5], (0.8, 0.5, 0.2))  # far away: untouched
    np.testing.assert_allclose(p.mean(axis=0), lum_before, rtol=1e-5)
    small = np.zeros_like(plateaus); small[10, 10] = True  # below the minimum area
    assert lrgb.neutralise_plateaus(p, small) == 0
