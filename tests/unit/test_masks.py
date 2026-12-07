import numpy as np

from jwstcomp.masks import binary_mask, feather, mask_weight


def test_every_label_gives_same_mask_strength():
    labels = np.zeros((10, 50), dtype=np.int32)
    for i in range(1, 41):
        labels[2:8, i] = i
    m = binary_mask(labels)
    assert m[2:8, 1:41].all()
    assert not m[:, 0].any() and not m[:, 41:].any()
    weights = mask_weight(feather(m, 0))
    assert np.unique(weights[2:8, 1:41]).tolist() == [1.0]


def test_float_labels_with_nan():
    m = binary_mask(np.array([np.nan, 0.0, 3.0]))
    assert m.tolist() == [False, False, True]


def test_feather_keeps_interior_opaque_and_softens_outside():
    mask = np.zeros((41, 41), dtype=bool)
    mask[10:31, 10:31] = True
    f = feather(mask, 2.0)
    assert f.dtype == np.uint8
    assert (f[10:31, 10:31] == 255).all()
    assert 0 < f[20, 8] < 255  # just outside the edge
    assert f[20, 0] == 0  # far outside
