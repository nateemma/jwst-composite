"""Merging files of one filter (research.md R4): averaged, never summed."""

import os

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS

from jwstcomp import layers, merge
from jwstcomp.filters import FILTERS
from jwstcomp.fitsio import Exposure
from jwstcomp.layers import AlignedLayer
from jwstcomp.settings import FilterGroup

GRID = (60, 80)


def _grid_wcs():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [40, 30]
    w.wcs.cdelt = [-1e-5, 1e-5]
    return w


def tile(stem, origin, shape, value, clip=(0, 1)):
    box = (slice(origin[0], origin[0] + shape[0]), slice(origin[1], origin[1] + shape[1]))
    data = np.broadcast_to(np.asarray(value, np.float32), shape).astype(np.float32).copy()
    return AlignedLayer(stem, FILTERS["F770W"], data, _grid_wcs().slice(box), clip, "fp",
                        origin=origin, grid_shape=GRID)


def test_equal_overlapping_tiles_are_not_doubled():
    a, b = tile("a", (0, 0), (40, 50), 0.4), tile("b", (10, 20), (40, 50), 0.4)
    m = merge.merge_layers([a, b], [1.0, 1.0], 8, "F770W")
    full = m.full_data()
    np.testing.assert_allclose(full[np.isfinite(full)], 0.4, rtol=1e-6)
    assert np.isfinite(full).sum() == 40 * 50 * 2 - 30 * 30
    assert m.stem == "merged_F770W" and m.clip == (0, 1) and m.origin == (0, 0)


def test_single_tile_unchanged():
    rng = np.random.default_rng(0)
    t = tile("a", (5, 7), (20, 30), rng.random((20, 30)))
    m = merge.merge_layers([t], [3.0], 8, "F770W")
    np.testing.assert_allclose(m.full_data(), t.full_data(), rtol=1e-6, equal_nan=True)


def test_single_coverage_pixels_equal_their_tile_and_overlap_is_between():
    rng = np.random.default_rng(1)
    a = tile("a", (0, 0), (40, 50), 0.2 + 0.4 * rng.random((40, 50)))
    b = tile("b", (10, 20), (40, 50), 0.2)
    b.data[:] = a.full_data()[10:50, 20:70]  # same sky where they overlap...
    b.data[30:, :] = 0.6  # ...and its own sky outside
    full = merge.merge_layers([a, b], [1.0, 1.0], 8, "F770W").full_data()
    np.testing.assert_allclose(full[0:10, 0:50], a.data[0:10], rtol=1e-6)
    np.testing.assert_allclose(full[40:50, 50:70], 0.6, rtol=1e-6)
    np.testing.assert_allclose(full[10:40, 20:50], a.data[10:40, 20:50], rtol=1e-5)


def test_deeper_tile_dominates_overlap():
    a, b = tile("a", (0, 0), (60, 80), 0.2), tile("b", (0, 0), (60, 80), 0.2)
    a.data[30, 40] = 1.0
    full = merge.merge_layers([a, b], [1.0, 9.0], 8, "F770W").full_data()
    np.testing.assert_allclose(full[30, 40], (1.0 + 9 * 0.2) / 10, rtol=1e-5)


def test_background_offsets_match_overlapping_tiles():
    a = tile("a", (0, 0), (40, 50), 0.10)
    b = tile("b", (10, 20), (40, 50), 0.45)  # same sky, higher pedestal
    c = tile("c", (30, 60), (30, 20), 0.30)  # overlaps only b
    d = tile("d", (50, 0), (10, 10), 0.90)  # overlaps nothing: put on a's sky level
    off = merge.background_offsets([a, b, c, d])
    np.testing.assert_allclose(off, [0.0, 0.35, 0.20, 0.80], atol=1e-6)


def test_separate_tile_groups_share_sky_level():
    a, b = tile("a", (0, 0), (20, 30), 0.1), tile("b", (10, 20), (20, 30), 0.3)
    c, d = tile("c", (40, 0), (20, 30), 0.7), tile("d", (40, 20), (20, 30), 0.5)
    off = merge.background_offsets([a, b, c, d])
    np.testing.assert_allclose(off, [0.0, 0.2, 0.6, 0.4], atol=1e-6)


def test_offset_tiles_merge_without_seam():
    rng = np.random.default_rng(2)
    sky = 0.05 + 0.5 * rng.random(GRID).astype(np.float32)
    a = tile("a", (0, 0), (40, 50), 0)
    b = tile("b", (10, 20), (50, 60), 0)
    a.data[:] = sky[0:40, 0:50]
    b.data[:] = sky[10:60, 20:80] + 0.3  # pedestal from different sky subtraction
    full = merge.merge_layers([a, b], [1.0, 1.0], 8, "F770W").full_data()
    fp = np.isfinite(full)
    np.testing.assert_allclose(full[fp], sky[fp], atol=1e-5)


def test_merged_values_never_negative():
    a = tile("a", (0, 0), (40, 50), 0.5)
    b = tile("b", (10, 20), (40, 50), 0.9)
    b.data[30:, 30:] = 0.0  # below a's level once shifted
    full = merge.merge_layers([a, b], [1.0, 1.0], 8, "F770W").full_data()
    assert np.nanmin(full) >= 0.0


def test_taper_rises_from_floor_to_one():
    fp = np.zeros((50, 50), bool)
    fp[5:45, 5:45] = True
    t = merge.edge_taper(fp, 10)
    assert t[~fp].max() == 0
    assert t[25, 25] == 1.0
    assert merge.TAPER_FLOOR <= t[5, 25] < 0.2
    row = t[25, 5:26]
    assert (np.diff(row) >= -1e-6).all()  # monotonic towards the interior


def test_taper_reduced_resolution_close_to_exact():
    fp = np.zeros((400, 300), bool)
    fp[20:380, 30:290] = True
    t = merge.edge_taper(fp, 64)  # uses the 8× reduced distance transform
    from scipy import ndimage
    exact = np.clip(ndimage.distance_transform_edt(np.pad(fp, 1))[1:-1, 1:-1] / 64, merge.TAPER_FLOOR, 1)
    assert np.abs(t[fp] - exact[fp]).max() < 10 / 64


def test_different_clip_ranges_rejected():
    a, b = tile("a", (0, 0), (10, 10), 0.1), tile("b", (0, 0), (10, 10), 0.1, clip=(0, 2))
    with pytest.raises(ValueError, match="brightness scaling"):
        merge.merge_layers([a, b], [1, 1], 8, "F770W")


def test_inputs_hash_depends_on_stem_set_only():
    assert merge.inputs_hash(["b", "a"]) == merge.inputs_hash(["a", "b"])
    assert merge.inputs_hash(["a"]) != merge.inputs_hash(["a", "b"])


def test_exposure_weight(tmp_path):
    p = tmp_path / "x_i2d.fits"
    fits.PrimaryHDU(header=fits.Header({"EFFEXPTM": 1332.0})).writeto(p)
    assert merge.exposure_weight(p) == 1332.0
    q = tmp_path / "y_i2d.fits"
    fits.PrimaryHDU().writeto(q)
    assert merge.exposure_weight(q) == 1.0


def test_paths_and_up_to_date(tmp_path):
    target = tmp_path / "T"
    assert merge.merged_path(target, "F770W") != merge.merged_path(target, "F770W", 4)
    for s, origin in (("a", (0, 0)), ("b", (10, 20))):
        layers.write_layer(layers.aligned_path(target, s), tile(s, origin, (40, 50), 0.3))
        fits.PrimaryHDU().writeto(target / f"{s}_i2d.fits")
    group = FilterGroup(FILTERS["F770W"], ("a", "b"))
    exps = [Exposure(target / f"{s}_i2d.fits", FILTERS["F770W"], s) for s in ("a", "b")]
    inputs = [layers.aligned_path(target, s) for s in ("a", "b")]
    out = merge.merged_path(target, "F770W")
    assert not merge.is_up_to_date(out, inputs, group.stems)
    assert merge.merge_target(target, [group], exps).startswith("ran (1 of 1")
    assert merge.is_up_to_date(out, inputs, group.stems)
    assert not merge.is_up_to_date(out, inputs[:1], ("a",))  # different stem set
    assert merge.merge_target(target, [group], exps) == "up-to-date"
    later = out.stat().st_mtime + 5
    os.utime(inputs[1], (later, later))
    assert not merge.is_up_to_date(out, inputs, group.stems)
    back = layers.read_layer(out)
    assert layers.read_layer_header(out)["NTILES"] == 2
    np.testing.assert_allclose(back.data[np.isfinite(back.data)], 0.3, rtol=1e-6)
    # preview merge is separate and smaller
    assert merge.merge_target(target, [group], exps, preview=2).startswith("ran")
    small = layers.read_layer(merge.merged_path(target, "F770W", 2))
    assert tuple(small.grid_shape) == (GRID[0] // 2, GRID[1] // 2)


def test_missing_aligned_layer_skips(tmp_path):
    group = FilterGroup(FILTERS["F770W"], ("nope",))
    assert merge.merge_target(tmp_path, [group], []).startswith("skipped (run align first")
