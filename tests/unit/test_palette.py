import pytest

from jwstcomp.colour import hue_deg
from jwstcomp.filters import FILTERS, lookup
from jwstcomp.palette import TABLE, WHITE, Palette, hue_colour

import numpy as np

NGC628 = ["F360M", "F200W", "F335M", "F300M", "F560W", "F770W", "F1000W", "F1130W", "F2100W"]


def pal(names, kind="rank"):
    return Palette.for_filters([FILTERS[n] for n in names], kind)


def hue(rgb):
    return float(hue_deg(np.array(rgb, dtype=np.float32)))


def test_shortest_blue_longest_red():
    p = pal(NGC628)
    assert p.filters[0].name == "F200W" and p.filters[-1].name == "F2100W"
    assert hue(p.colour(FILTERS["F200W"])) == pytest.approx(240, abs=0.5)
    assert hue(p.colour(FILTERS["F2100W"])) == pytest.approx(0, abs=0.5)


def test_wavelength_order_preserved():
    """Principle I: shorter wavelength never redder (hue decreases monotonically)."""
    p = pal(NGC628)
    hues = [hue(p.colour(f)) for f in p.filters]
    assert all(a > b for a, b in zip(hues, hues[1:]))
    # also for absent filters placed between them
    every = sorted(FILTERS.values(), key=lambda f: f.pivot_nm)
    hs = [hue(p.colour(f)) % 360 for f in every]
    assert all(a >= b - 1e-6 for a, b in zip(hs, hs[1:]))


def test_even_spacing_by_rank():
    p = pal(["F200W", "F444W", "F1130W"])
    assert [p.position(f) for f in p.filters] == [0.0, 0.5, 1.0]
    assert hue(p.colour(FILTERS["F444W"])) == pytest.approx(120, abs=0.5)  # green


def test_absent_filter_interpolated_and_clamped():
    p = pal(["F200W", "F444W"])
    mid = p.position(FILTERS["F300M"])
    assert 0 < mid < 1
    assert p.position(FILTERS["F070W"]) == 0.0 and p.position(FILTERS["F2100W"]) == 1.0


def test_single_filter_is_white_and_order_independent():
    assert pal(["F200W"]).colour(FILTERS["F200W"]) == WHITE
    assert pal(NGC628) == pal(list(reversed(NGC628)))
    assert pal(NGC628 + NGC628).filters == pal(NGC628).filters


def test_saturation_constant_and_unit_max():
    p = pal(NGC628)
    for f in p.filters:
        c = np.array(p.colour(f))
        assert c.max() == pytest.approx(1.0)
        assert 1 - c.min() / c.max() == pytest.approx(0.85, abs=1e-3)


def test_table_palette_and_unknown_filter():
    assert pal(NGC628, TABLE).colour(FILTERS["F335M"]) == FILTERS["F335M"].colour
    unknown = lookup("F9999X")
    assert pal(NGC628).colour(unknown) == unknown.colour
    with pytest.raises(ValueError):
        Palette.for_filters([], "rainbow")


def test_hue_colour_endpoints():
    assert hue(hue_colour(0)) == pytest.approx(240, abs=0.5)
    assert hue(hue_colour(1)) == pytest.approx(0, abs=0.5)


def test_span_keeps_wavelength_order_within_warm_range():
    miri = [FILTERS[n] for n in ("F560W", "F770W", "F1130W", "F2100W")]
    pal = Palette.for_filters(miri, span=(0.72, 1.0))
    assert pal.colour(miri[0]) == hue_colour(0.72) and pal.colour(miri[-1]) == hue_colour(1.0)
    hues = [hue_deg(np.array(pal.colour(f))) for f in miri]
    assert all(a > b for a, b in zip(hues, hues[1:]))  # shorter is never redder
    single = Palette.for_filters(miri[:1], span=(0.72, 1.0))
    assert single.colour(miri[0]) == hue_colour(0.86)


def test_saturation_is_per_palette():
    nircam = [FILTERS[n] for n in ("F090W", "F444W")]
    pale = Palette.for_filters(nircam, saturation=0.6)
    assert pale.colour(nircam[0]) == hue_colour(0.0, 0.6) == (0.4, 0.4, 1.0)
    assert Palette.for_filters(nircam).colour(nircam[0]) == hue_colour(0.0)  # default 0.85
