import numpy as np
import pytest
from astropy.wcs import WCS

from jwstcomp.filters import FILTERS
from jwstcomp.layers import (
    AlignedLayer,
    atomic_write,
    read_composite,
    read_layer,
    write_composite,
    write_layer,
)


def _wcs(n=16):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [n / 2, n / 2]
    w.wcs.cdelt = [-1e-5, 1e-5]
    return w


def _layer(rng, n=16):
    data = rng.random((n, n)).astype(np.float32) * 1e-3  # faint, many distinct levels
    data[0, :4] = np.nan
    return AlignedLayer("stem", FILTERS["F444W"], data, _wcs(n), (0.1, 5.0), "abc")


def test_layer_round_trip_is_lossless(tmp_path):
    layer = _layer(np.random.default_rng(1))
    path = tmp_path / "aligned" / "stem.fits"
    write_layer(path, layer)
    back = read_layer(path)
    np.testing.assert_array_equal(back.data, layer.data)  # bit identical, NaN included
    assert back.filter.name == "F444W"
    assert back.clip == (0.1, 5.0)
    assert back.fingerprint == "abc"


def test_preview_block_reduces(tmp_path):
    layer = _layer(np.random.default_rng(2))
    path = tmp_path / "l.fits"
    write_layer(path, layer)
    back = read_layer(path, preview=4)
    assert back.data.shape == (4, 4)


def test_extra_header_cards(tmp_path):
    from jwstcomp.layers import read_layer_header
    path = tmp_path / "l.fits"
    write_layer(path, _layer(np.random.default_rng(4)), extra={"MERGEVER": 1, "MERGEIN": ("ab", "x")})
    h = read_layer_header(path)
    assert h["MERGEVER"] == 1 and h["MERGEIN"] == "ab"


def test_composite_round_trip(tmp_path):
    rgb = np.random.default_rng(3).random((8, 10, 3)).astype(np.float32)
    fp = np.ones((8, 10), dtype=bool)
    fp[0] = False
    write_composite(tmp_path / "c.fits", rgb, fp, _wcs())
    rgb2, fp2, wcs2 = read_composite(tmp_path / "c.fits")
    assert wcs2 is not None and wcs2.wcs.ctype[0] == "RA---TAN"
    np.testing.assert_array_equal(rgb2, rgb)
    np.testing.assert_array_equal(fp2, fp)


def test_atomic_write_leaves_nothing_on_failure(tmp_path):
    target = tmp_path / "out.fits"
    with pytest.raises(RuntimeError):
        with atomic_write(target) as tmp:
            tmp.write_text("partial")
            raise RuntimeError("interrupted")
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []


def test_atomic_write_replaces_on_success(tmp_path):
    target = tmp_path / "out.txt"
    target.write_text("old")
    with atomic_write(target) as tmp:
        tmp.write_text("new")
    assert target.read_text() == "new"


def test_preview_cache_reused_and_refreshed(tmp_path):
    from jwstcomp import layers
    import os
    n = 16
    data = np.arange(n * n, dtype=np.float32).reshape(n, n)
    w = WCS(naxis=2); w.wcs.ctype = ["RA---TAN", "DEC--TAN"]; w.wcs.cdelt = [-1e-5, 1e-5]
    path = tmp_path / "s.fits"
    layers.write_layer(path, AlignedLayer("s", FILTERS["F200W"], data, w, (0, 1), "x"))
    first = layers.read_layer(path, preview=4)
    cache = layers.preview_cache_path(path, 4)
    assert cache.exists() and first.data.shape == (4, 4)
    np.testing.assert_allclose(layers.read_layer(path, preview=4).data, first.data)
    layers.write_layer(path, AlignedLayer("s", FILTERS["F200W"], data * 2, w, (0, 1), "x"))
    os.utime(path, ns=(cache.stat().st_mtime_ns + 10**9,) * 2)
    np.testing.assert_allclose(layers.read_layer(path, preview=4).data, first.data * 2)
