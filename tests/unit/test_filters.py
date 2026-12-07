import logging

import pytest

from jwstcomp import filters
from jwstcomp.filters import FILTERS, UNKNOWN_COLOUR, from_header, lookup


@pytest.mark.parametrize("name", sorted(FILTERS))
def test_every_table_filter_looks_up_to_itself(name):
    assert lookup(name).name == name
    assert lookup(name.lower()).name == name


@pytest.mark.parametrize("name", sorted(FILTERS))
def test_every_colour_is_valid(name):
    colour = FILTERS[name].colour
    assert len(colour) == 3
    assert all(0.0 <= c <= 1.0 for c in colour)
    assert max(colour) > 0


def test_instruments_are_known():
    assert {f.instrument for f in FILTERS.values()} == {"NIRCAM", "MIRI"}


@pytest.mark.parametrize(
    "text, expected",
    [
        ("clear-f200w", "F200W"),
        ("F560W-BRIGHTSKY", "F560W"),
        ("jw02107-o040_t018_nircam_clear-f335m_img.png", "F335M"),
        ("f150w2-f162m", "F162M"),  # pupil-wheel narrow filter wins
        ("f444w-f470n", "F470N"),
        ("f405n-f444w", "F405N"),
    ],
)
def test_lookup_normalises_decorations(text, expected):
    assert lookup(text).name == expected


@pytest.mark.parametrize(
    "filt, pupil, expected",
    [("F200W", "CLEAR", "F200W"), ("F150W2", "F162M", "F162M"), ("F444W", "F405N", "F405N"), ("F1130W", None, "F1130W")],
)
def test_from_header(filt, pupil, expected):
    assert from_header(filt, pupil, "NIRCAM").name == expected


def test_unknown_filter_warns_and_is_grey(caplog):
    with caplog.at_level(logging.WARNING, logger=filters.__name__):
        f = lookup("F999X")
    assert f.colour == UNKNOWN_COLOUR
    assert "Unknown filter" in caplog.text


def test_f150w2_typo_fixed():
    assert FILTERS["F150W2"].colour == (0.56, 0.79, 0.98)
