"""End-to-end checks on a tiny synthetic target (see tests/conftest.py)."""

import numpy as np

from jwstcomp import align, fitsio, layers


def _aligned(target):
    return {e.stem: layers.read_layer(layers.aligned_path(target, e.stem)) for e in fitsio.find_exposures(target)}


def test_exposures_found_with_filters_from_header(synthetic_target):
    exps = fitsio.find_exposures(synthetic_target)
    assert [e.filter.name for e in exps] == ["F200W", "F444W", "F1130W"]
    assert all(e.segm_path is not None for e in exps)


def test_align_produces_one_shared_grid(synthetic_target):
    assert align.align_target(synthetic_target).startswith("ran")
    aligned = _aligned(synthetic_target)
    shapes = {a.data.shape for a in aligned.values()}
    assert len(shapes) == 1  # FR-011
    for a in aligned.values():
        finite = a.data[np.isfinite(a.data)]
        assert finite.min() >= 0.0 and finite.max() <= 1.0
        assert a.mask is not None and a.mask.dtype == np.uint8


def test_masks_are_binary_regardless_of_label(synthetic_target):
    align.align_target(synthetic_target)
    for a in _aligned(synthetic_target).values():
        # fully inside any source the mask is 255, never a label-dependent fraction
        values = set(np.unique(a.mask).tolist())
        assert 255 in values
        interior = a.mask[a.mask > 250]
        assert (interior == 255).all()


def test_saturated_hole_filled_white(synthetic_target):
    align.align_target(synthetic_target)
    f200 = _aligned(synthetic_target)["jw09999-o001_t001_nircam_clear-f200w"]
    footprint = np.isfinite(f200.data)
    # interior of the footprint has no NaN left: the 5x5 hole became 1.0
    ys, xs = np.nonzero(footprint)
    core = f200.data[ys.min() + 3 : ys.max() - 3, xs.min() + 3 : xs.max() - 3]
    assert np.isfinite(core).all()
    assert (f200.data == 1.0).sum() >= 1


def test_second_align_is_noop(synthetic_target):
    align.align_target(synthetic_target)
    path = next((synthetic_target / "aligned").glob("*.fits"))
    mtime = path.stat().st_mtime_ns
    assert align.align_target(synthetic_target) == "up-to-date"
    assert path.stat().st_mtime_ns == mtime
