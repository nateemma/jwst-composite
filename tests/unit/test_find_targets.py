"""tools/find_targets.py: filtering, grouping and ranking of MAST rows (no network)."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
from astropy.table import Table

_spec = importlib.util.spec_from_file_location(
    "find_targets", Path(__file__).resolve().parents[2] / "tools" / "find_targets.py")
F = importlib.util.module_from_spec(_spec)
sys.modules["find_targets"] = F  # dataclasses look the module up
_spec.loader.exec_module(F)


def rows(*specs):
    """specs: (target, instrument, filters, ra, dec[, class, title, obs_id, ptype])."""
    cols = {k: [] for k in ("obsid", "obs_id", "target_name", "target_classification",
                            "instrument_name", "filters", "proposal_id", "proposal_type",
                            "s_ra", "s_dec", "s_region", "obs_title")}
    for i, s in enumerate(specs):
        name, inst, filt, ra, dec, *rest = s
        cls, title, obs_id, ptype = (rest + ["", "", f"jw01234-o{i:03d}_t001_x", "GO"][len(rest):])
        cols["obsid"].append(str(i)); cols["obs_id"].append(obs_id)
        cols["target_name"].append(name); cols["target_classification"].append(cls)
        cols["instrument_name"].append(inst); cols["filters"].append(filt)
        cols["proposal_id"].append("1234"); cols["proposal_type"].append(ptype)
        cols["s_ra"].append(ra); cols["s_dec"].append(dec)
        cols["s_region"].append(f"POLYGON {ra} {dec} {ra + 0.01} {dec} {ra + 0.01} {dec + 0.01}")
        cols["obs_title"].append(title)
    return Table(cols)


def test_filter_name_takes_the_defining_filter():
    assert F.filter_name("F444W;F470N") == "F470N"
    assert F.filter_name("F150W2;F162M") == "F162M"
    assert F.filter_name("F770W") == "F770W"
    assert F.filter_name("F200W;MASKRND") == "F200W" and F.filter_name("CLEAR") is None


def test_usable_rows_drops_calibration_subarrays_and_solar_system():
    t = rows(("A", "NIRCAM/IMAGE", "F200W", 10, 0),
             ("B", "NIRCAM/IMAGE", "F200W", 10, 0, "", "", "jw1-o1_t1_nircam_clear-f200w-sub160p"),
             ("C", "MIRI/IMAGE", "F770W", 10, 0, "Solar System; Comet"),
             ("D", "MIRI/IMAGE", "F770W", 10, 0, "", "", "jw1-o2_t1_miri_f770w", "CAL"),
             ("E", "MIRI/IMAGE", "F770W", np.nan, 0))
    assert list(F.usable_rows(t)) == [0]


def test_group_rows_chains_nearby_positions():
    ra = np.array([10.0, 10.04, 10.08, 50.0])  # 2.4′ apart, chained; one far away
    labels = F.group_rows(ra, np.zeros(4), 3.0)
    assert labels[0] == labels[1] == labels[2] != labels[3]


def test_candidates_drop_surveys_and_rank_by_filters():
    t = rows(*[("NGC-1", "NIRCAM/IMAGE", f, 10, 0) for f in ("F090W", "F150W", "F200W")],
             ("NGC-1", "MIRI/IMAGE", "F770W", 10, 0),
             *[("NGC-2", "NIRCAM/IMAGE", f, 30, 0) for f in ("F090W", "F150W", "F200W", "F444W")],
             *[("FIELD-7", "NIRCAM/IMAGE", f, 50, 0, "", "COSMOS-Web: The JWST Cosmic Origins Survey")
               for f in ("F090W", "F150W", "F200W", "F277W", "F444W")])
    cands = F.candidates(t)
    assert sorted(c.name for c in cands) == ["NGC-1", "NGC-2"]  # survey dropped
    assert {c.name for c in F.candidates(t, surveys=True)} >= {"FIELD-7"}
    ranked = F.rank(cands, need_miri=False, min_nircam=3, kind=None, include_have=False)
    assert [c.name for c in ranked] == ["NGC-1", "NGC-2"]  # 4 filters + both-instrument bonus
    assert [c.name for c in F.rank(cands, True, 3, None, False)] == ["NGC-1"]
    assert F.rank(cands, False, 5, None, False) == []


def test_mark_local_flags_targets_you_have():
    t = rows(*[("NGC-1", "NIRCAM/IMAGE", f, 10, 0) for f in ("F090W", "F150W", "F200W")])
    cands = F.candidates(t)
    F.mark_local(cands, t, [("Mine", 10.01, 0.01)], 3.0)
    assert cands[0].have == "Mine"
    assert F.rank(cands, False, 3, None, include_have=False) == []


def test_program_is_read_from_product_file_name():
    assert F._program("jw01783-o003_t009_nircam_clear-f150w_i2d.fits") == "1783"
    assert F._program("jw03435-o002_t001_miri_f1000w_i2d.fits") == "3435"
    assert F._program("hst_12345_i2d.fits") == ""
