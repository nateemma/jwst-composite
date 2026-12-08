"""Aligned layers stored as cutouts of the mosaic (FORMAT_VERSION 2)."""

import numpy as np
import pytest
from astropy.wcs import WCS

from jwstcomp import compose, config, layers
from jwstcomp.filters import FILTERS
from jwstcomp.layers import AlignedLayer

GRID = (40, 60)


def _grid_wcs():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [30, 20]
    w.wcs.cdelt = [-1e-5, 1e-5]
    return w


def _cutout(stem, origin, shape, value, mask=False):
    box = (slice(origin[0], origin[0] + shape[0]), slice(origin[1], origin[1] + shape[1]))
    data = np.full(shape, value, dtype=np.float32)
    m = np.full(shape, 255, dtype=np.uint8) if mask else None
    return AlignedLayer(stem, FILTERS[stem.upper()], data, m, _grid_wcs().slice(box), (0, 1), "x",
                        origin=origin, grid_shape=GRID)


def test_round_trip_keeps_placement(tmp_path):
    layer = _cutout("f1130w", (7, 11), (13, 17), 0.5, mask=True)
    layers.write_layer(tmp_path / "a.fits", layer)
    back = layers.read_layer(tmp_path / "a.fits")
    assert back.origin == (7, 11) and tuple(back.grid_shape) == GRID
    np.testing.assert_allclose(back.grid_wcs.wcs.crpix, _grid_wcs().wcs.crpix)
    full = back.full_data()
    assert full.shape == GRID and np.isfinite(full).sum() == 13 * 17
    assert np.all(full[7:20, 11:28] == 0.5)


@pytest.mark.parametrize("origin", [(0, 0), (3, 5), (7, 11), (33, 50)])
def test_shrink_matches_shrinking_the_full_mosaic(origin):
    rng = np.random.default_rng(0)
    shape = (min(13, GRID[0] - origin[0]), min(17, GRID[1] - origin[1]))
    layer = _cutout("f1130w", origin, shape, 0.0, mask=True)
    layer.data[:] = rng.random(shape, dtype=np.float32)
    small = layers.shrink(layer, 4)
    from jwstcomp.stretch import block_reduce
    expected = block_reduce(layer.full_data(), 4)
    assert tuple(small.grid_shape) == expected.shape
    np.testing.assert_allclose(small.full_data(), expected, equal_nan=True)
    np.testing.assert_array_equal(small.full_mask(), block_reduce(layer.full_mask(), 4))
    np.testing.assert_allclose(small.grid_wcs.wcs.crpix,
                               _grid_wcs().slice((slice(None, None, 4),) * 2).wcs.crpix)


def test_compose_places_cutouts(tmp_path):
    target = tmp_path / "T"
    base = AlignedLayer("f200w", FILTERS["F200W"], np.full(GRID, 0.2, np.float32), None,
                        _grid_wcs(), (0, 1), "x")
    layers.write_layer(layers.aligned_path(target, "f200w"), base)
    layers.write_layer(layers.aligned_path(target, "f1130w"), _cutout("f1130w", (10, 20), (5, 8), 1.0))
    by_stem = {"f200w": FILTERS["F200W"], "f1130w": FILTERS["F1130W"]}
    cfg, errs = config.parse_config(
        {"name": "c", "layers": [{"file": "f200w"}, {"file": "f1130w", "blend": "normal"}]},
        target / "c.yaml", set(by_stem), set(), by_stem)
    assert not errs
    compose.render(cfg, target)
    rgb, fp, wcs = layers.read_composite(layers.composite_path(target, "c"))
    assert rgb.shape == (*GRID, 3) and fp.all()
    inside = rgb[10:15, 20:28]
    outside = rgb[0:10]
    # inside the cutout the colour is F1130W's; outside it is F200W's
    from jwstcomp.palette import Palette
    pal = Palette.for_filters([FILTERS["F200W"], FILTERS["F1130W"]])
    col = np.array(pal.colour(FILTERS["F1130W"])) / max(pal.colour(FILTERS["F1130W"]))
    np.testing.assert_allclose(inside / inside.max(axis=2, keepdims=True), np.broadcast_to(col, inside.shape), atol=1e-5)
    base_col = np.array(pal.colour(FILTERS["F200W"]))
    np.testing.assert_allclose(outside / outside.max(axis=2, keepdims=True), np.broadcast_to(base_col, outside.shape), atol=1e-5)
    np.testing.assert_allclose(wcs.wcs.crpix, _grid_wcs().wcs.crpix)
