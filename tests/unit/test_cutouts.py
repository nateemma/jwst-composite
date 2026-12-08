"""Aligned layers stored as cutouts of the mosaic."""

import numpy as np
import pytest
from astropy.wcs import WCS

from jwstcomp import layers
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


def _cutout(stem, origin, shape, value):
    box = (slice(origin[0], origin[0] + shape[0]), slice(origin[1], origin[1] + shape[1]))
    data = np.full(shape, value, dtype=np.float32)
    return AlignedLayer(stem, FILTERS[stem.upper()], data, _grid_wcs().slice(box), (0, 1), "x",
                        origin=origin, grid_shape=GRID)


def test_round_trip_keeps_placement(tmp_path):
    layer = _cutout("f1130w", (7, 11), (13, 17), 0.5)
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
    layer = _cutout("f1130w", origin, shape, 0.0)
    layer.data[:] = rng.random(shape, dtype=np.float32)
    small = layers.shrink(layer, 4)
    from jwstcomp.stretch import block_reduce
    expected = block_reduce(layer.full_data(), 4)
    assert tuple(small.grid_shape) == expected.shape
    np.testing.assert_allclose(small.full_data(), expected, equal_nan=True)
    np.testing.assert_allclose(small.grid_wcs.wcs.crpix,
                               _grid_wcs().slice((slice(None, None, 4),) * 2).wcs.crpix)
