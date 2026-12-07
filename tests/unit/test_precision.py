"""User Story 2: full precision between steps, single stretch, order independence."""

from pathlib import Path

import numpy as np
import yaml
from astropy.wcs import WCS
from PIL import Image

from jwstcomp import compose, config, layers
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
    layer = AlignedLayer("s", FILTERS["F200W"], faint, None, _wcs(n), (0, 1), "x")
    layers.write_layer(tmp_path / "s.fits", layer)
    back = layers.read_layer(tmp_path / "s.fits").data
    assert np.unique(back).size > 10_000
    np.testing.assert_array_equal(back, faint)


def _make_target(tmp_path: Path, names: list[str]) -> Path:
    rng = np.random.default_rng(7)
    target = tmp_path / "T"
    (target / "aligned").mkdir(parents=True)
    n = 32
    for name in names:
        data = rng.random((n, n)).astype(np.float32)
        layers.write_layer(
            layers.aligned_path(target, name),
            AlignedLayer(name, FILTERS[name.upper()], data, None, _wcs(n), (0, 1), "x"),
        )
    return target


def _configs(target, stems, data):
    filters_by_stem = {s: FILTERS[s.upper()] for s in stems}
    cfg, errs = config.parse_config(data, target / "c.yaml", set(stems), set(), filters_by_stem)
    assert not errs, errs
    return cfg


def test_add_composition_is_order_independent(tmp_path):
    stems = ["f200w", "f444w", "f1130w"]
    target = _make_target(tmp_path, stems)
    a = _configs(target, stems, {"name": "a", "layers": [{"file": s} for s in stems]})
    b = _configs(target, stems, {"name": "b", "layers": [{"file": s} for s in reversed(stems)]})
    compose.render(a, target)
    compose.render(b, target)
    ra, _, _ = layers.read_composite(layers.composite_path(target, "a"))
    rb, _, _ = layers.read_composite(layers.composite_path(target, "b"))
    np.testing.assert_allclose(ra, rb, rtol=1e-6)
    pa = np.asarray(Image.open(target / "a.png"))
    pb = np.asarray(Image.open(target / "b.png"))
    assert np.abs(pa.astype(int) - pb.astype(int)).max() <= 1


def test_no_renormalisation_between_layers(tmp_path):
    """A layer that adds nothing (opacity 0) must not change the result."""
    stems = ["f200w", "f444w"]
    target = _make_target(tmp_path, stems)
    one = _configs(target, stems, {"name": "one", "layers": [{"file": "f200w"}]})
    two = _configs(target, stems, {"name": "two",
                                   "layers": [{"file": "f200w"}, {"file": "f444w", "opacity": 0.0}]})
    compose.render(one, target)
    compose.render(two, target)
    r1, _, _ = layers.read_composite(layers.composite_path(target, "one"))
    r2, _, _ = layers.read_composite(layers.composite_path(target, "two"))
    np.testing.assert_allclose(r1, r2)
