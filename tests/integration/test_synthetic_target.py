"""End-to-end checks of align → merge → compose on a tiny synthetic target (tests/conftest.py)."""

import numpy as np

from jwstcomp import align, compose, fitsio, layers, merge, settings
from jwstcomp.colour import hue_deg, hue_distance
from jwstcomp.filters import FILTERS
from jwstcomp.settings import Settings


def _aligned(target):
    return {e.stem: layers.read_layer(layers.aligned_path(target, e.stem)) for e in fitsio.find_exposures(target)}


def _prepare(target, s=Settings()):
    exps = fitsio.find_exposures(target)
    align.align_target(target)
    groups = settings.filter_groups(exps, s)
    merge.merge_target(target, groups, exps)
    return exps, groups


def test_exposures_found_with_filters_from_header(synthetic_target):
    exps = fitsio.find_exposures(synthetic_target)
    assert [e.filter.name for e in exps] == ["F200W", "F444W", "F1130W", "F1130W"]


def test_align_produces_one_shared_grid_without_masks(synthetic_target):
    assert align.align_target(synthetic_target).startswith("ran")
    aligned = _aligned(synthetic_target)
    assert len({tuple(a.grid_shape) for a in aligned.values()}) == 1
    for a in aligned.values():
        finite = a.data[np.isfinite(a.data)]
        assert finite.min() >= 0.0  # 99.5th percentile → 1; brighter cores are kept above 1
        assert not hasattr(a, "mask")
    assert max(np.nanmax(a.data) for a in aligned.values()) > 1.0
    # both tiles of one filter share one brightness scaling (merge relies on it)
    clips = {a.clip for a in aligned.values() if a.filter.name == "F1130W"}
    assert len(clips) == 1


def test_saturated_hole_filled_white(synthetic_target):
    align.align_target(synthetic_target)
    f200 = _aligned(synthetic_target)["jw09999-o001_t001_nircam_clear-f200w"]
    ys, xs = np.nonzero(np.isfinite(f200.data))
    core = f200.data[ys.min() + 3 : ys.max() - 3, xs.min() + 3 : xs.max() - 3]
    assert np.isfinite(core).all()
    from jwstcomp.lrgb import flat_plateau
    assert flat_plateau(f200.data).any()  # filled with one bright value (≥ 1): a flat plateau


def test_second_align_is_noop(synthetic_target):
    align.align_target(synthetic_target)
    path = next((synthetic_target / "aligned").glob("*.fits"))
    mtime = path.stat().st_mtime_ns
    assert align.align_target(synthetic_target) == "up-to-date"
    assert path.stat().st_mtime_ns == mtime


def test_merged_tiles_cover_union_and_average_overlap(synthetic_target):
    _prepare(synthetic_target)
    tiles = [a for a in _aligned(synthetic_target).values() if a.filter.name == "F1130W"]
    merged = layers.read_layer(merge.merged_path(synthetic_target, "F1130W"))
    m = merged.full_data()
    fps = [np.isfinite(t.full_data()) for t in tiles]
    np.testing.assert_array_equal(np.isfinite(m), fps[0] | fps[1])
    both = fps[0] & fps[1]
    assert both.sum() > 20
    off = merge.background_offsets(tiles)  # tiles are first put on one background level
    a, b = (np.fmax(t.full_data() - np.float32(o), 0) for t, o in zip(tiles, off))
    lo = np.minimum(a, b)[both]
    hi = np.maximum(a, b)[both]
    assert ((m[both] >= lo - 1e-6) & (m[both] <= hi + 1e-6)).all()  # an average, never a sum


def test_composite_has_background_luminance(synthetic_target):
    _, groups = _prepare(synthetic_target)
    out = compose.render(synthetic_target, Settings(crop="none"), groups)
    bg, fp, _ = layers.read_composite(out.background_linear)
    comp, cfp, _ = layers.read_composite(out.composite_linear)
    np.testing.assert_array_equal(fp, cfp)
    np.testing.assert_allclose(comp.mean(axis=2), bg.mean(axis=2), rtol=1e-4, atol=1e-7)
    assert not np.allclose(comp, bg)  # but coloured differently


def test_lone_filter_keeps_its_hue_in_the_background(synthetic_target):
    _, groups = _prepare(synthetic_target)
    out = compose.render(synthetic_target, Settings(crop="none"), groups)
    bg, fp, _ = layers.read_composite(out.background_linear)
    pal = settings.palette(groups, Settings())
    aligned = _aligned(synthetic_target)
    f200 = np.isfinite(aligned["jw09999-o001_t001_nircam_clear-f200w"].full_data())
    f444 = np.isfinite(aligned["jw09999-o001_t001_nircam_clear-f444w"].full_data())
    alone = f200 & ~f444 & (bg.max(axis=2) > 1e-4)
    assert alone.sum() > 5
    # white balance shifts each filter's colour, but one filter alone has one hue everywhere
    hues = hue_deg(bg[alone])
    assert hue_distance(hues, np.median(hues)).max() < 0.5
    # and it stays on the blue side of F444W, as in the palette
    assert hue_distance(np.median(hues), hue_deg(np.array(pal.colour(FILTERS["F200W"])))) < 60


def test_strong_miri_signal_colours_the_composite_red(synthetic_target):
    """The longest filter (F1130W) is red in the palette; where it is bright, the composite
    leans red while keeping the background's brightness."""
    _, groups = _prepare(synthetic_target)
    out = compose.render(synthetic_target, Settings(crop="none"), groups)
    bg, fp, _ = layers.read_composite(out.background_linear)
    comp, _, _ = layers.read_composite(out.composite_linear)
    miri = np.isfinite(layers.read_layer(merge.merged_path(synthetic_target, "F1130W")).full_data())
    bright = fp & miri & (comp.mean(axis=2) > np.percentile(comp.mean(axis=2)[fp], 90))
    assert bright.sum() > 3
    red_share_bg = (bg[bright][:, 0] / bg[bright].sum(axis=1)).mean()
    red_share = (comp[bright][:, 0] / comp[bright].sum(axis=1)).mean()
    assert red_share > red_share_bg


def test_crop_nircam_frames_nircam_data(synthetic_target):
    _, groups = _prepare(synthetic_target)
    infos = [i for i in layers.target_layers(synthetic_target) if i.instrument == "NIRCAM"]
    y0 = min(i.data_box[0].start for i in infos)
    x0 = min(i.data_box[1].start for i in infos)
    y1 = max(i.data_box[0].stop for i in infos)
    x1 = max(i.data_box[1].stop for i in infos)
    out = compose.render(synthetic_target, Settings(), groups)
    (oy, ox), grid = layers.composite_placement(out.composite_linear)
    comp, _, _ = layers.read_composite(out.composite_linear)
    assert (oy, ox) == (y0, x0) and comp.shape[:2] == (y1 - y0, x1 - x0)
    assert tuple(grid) == tuple(infos[0].grid_shape)


def test_no_nircam_uses_all_filters_as_background(synthetic_target):
    exps = fitsio.find_exposures(synthetic_target)
    s = settings.parse({"exclude": ["F200W", "F444W"]}, exps)
    _, groups = _prepare(synthetic_target, s)
    assert [g.name for g in groups] == ["F1130W"]
    out = compose.render(synthetic_target, s, groups)
    bg, fp, _ = layers.read_composite(out.background_linear)
    comp, _, _ = layers.read_composite(out.composite_linear)
    assert fp.sum() > 100
    np.testing.assert_allclose(comp, bg, rtol=1e-5, atol=1e-7)  # one filter: colour = background
