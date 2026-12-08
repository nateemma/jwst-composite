"""MIRI imager-field masking: coronagraph windows are not sky."""

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

from jwstcomp import fields, masks


def test_inside_convex_either_winding():
    sq = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
    xx = np.array([5.0, -1.0, 10.0, 11.0])
    yy = np.array([5.0, 5.0, 10.0, 5.0])
    assert fields.inside_convex(xx, yy, sq).tolist() == [True, False, True, False]
    assert fields.inside_convex(xx, yy, sq[::-1]).tolist() == [True, False, True, False]


def test_fill_polygon_clips_to_image():
    out = np.zeros((5, 5), bool)
    fields.fill_polygon(out, np.array([[2, -3], [9, -3], [9, 9], [2, 9]], float))
    assert out[:, 2:].all() and not out[:, :2].any()


def test_drop_segments_outside_drops_whole_segment():
    labels = np.zeros((4, 6), np.int32)
    labels[:, 0:3] = 1   # straddles the edge: 2/3 outside → dropped entirely
    labels[0, 5] = 2     # inside
    field = np.zeros((4, 6), bool)
    field[:, 2:] = True
    out = masks.drop_segments_outside(labels, field)
    assert (out[:, 0:3] == 0).all()
    assert out[0, 5] == 2
    assert labels[0, 0] == 1  # input untouched


def _wcs():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [150.0, 150.0]
    w.wcs.cdelt = [-1.0 / 3600, 1.0 / 3600]  # 1″ pixels: the 74″ × 113″ field fits
    return w


def _mosaic(tmp_path, instrume="MIRI", aperture="MIRIM_FULL"):
    cols = [fits.Column(name=n, format="D", array=[v]) for n, v in
            zip(fields.POINTING_COLUMNS, [-453.5, -373.4, 10.0, 20.0, 0.0])]
    cols.append(fits.Column(name="APERNAME", format="20A", array=[aperture]))
    hdul = fits.HDUList([fits.PrimaryHDU(header=fits.Header({"INSTRUME": instrume})),
                         fits.BinTableHDU.from_columns(cols, name="HDRTAB")])
    p = tmp_path / "x_i2d.fits"
    hdul.writeto(p)
    return p


def test_imager_field_is_the_illuminated_aperture(tmp_path):
    w = _wcs()
    field = fields.imager_field(_mosaic(tmp_path), (300, 300), w)
    assert field is not None and field.any() and not field.any(axis=0).all()
    v2, v3 = fields._miri_field_aperture().corners("tel")
    area = 0.5 * abs(np.dot(v2, np.roll(v3, 1)) - np.dot(v3, np.roll(v2, 1)))  # arcsec²
    assert abs(field.sum() - area) / area < 0.03  # 1″ pixels


def test_imager_field_ignores_other_instruments_and_coronagraphy(tmp_path):
    assert fields.imager_field(_mosaic(tmp_path, "NIRCAM"), (10, 10), _wcs()) is None
    (tmp_path / "x_i2d.fits").unlink()
    assert fields.imager_field(_mosaic(tmp_path, aperture="MIRIM_CORON1065"), (10, 10), _wcs()) is None


def test_drop_edge_rims_keeps_sources_that_touch_the_edge():
    valid = np.zeros((40, 40), bool)
    valid[5:35, 5:35] = True
    labels = np.zeros((40, 40), np.int32)
    labels[5:7, 5:35] = 1      # thin rim along the top edge → dropped
    labels[5:25, 15:30] = 2    # big source touching the same edge → kept
    labels[12, 12] = 3         # small source just inside the rim → kept
    out = masks.drop_edge_rims(labels, valid, width=5)
    assert (out[5:7, 5:15] == 0).all()
    assert (out[10:25, 15:30] == 2).all()
    assert out[12, 12] == 3
