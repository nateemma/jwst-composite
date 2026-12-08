"""Full precision between steps."""

import numpy as np
from astropy.wcs import WCS

from jwstcomp import layers
from jwstcomp.filters import FILTERS
from jwstcomp.layers import AlignedLayer


def _wcs(n):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [n / 2, n / 2]
    w.wcs.cdelt = [-1e-5, 1e-5]
    return w


def test_more_than_256_faint_levels_survive_storage(tmp_path):
    n = 128
    faint = np.linspace(0, 0.01, n * n, dtype=np.float32).reshape(n, n)  # all below 3/255
    layer = AlignedLayer("s", FILTERS["F200W"], faint, _wcs(n), (0, 1), "x")
    layers.write_layer(tmp_path / "s.fits", layer)
    back = layers.read_layer(tmp_path / "s.fits").data
    assert np.unique(back).size > 10_000
    np.testing.assert_array_equal(back, faint)
