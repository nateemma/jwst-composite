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
    shapes = {tuple(a.grid_shape) for a in aligned.values()}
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


# ---- User Story 1: colour fidelity -------------------------------------------------

from pathlib import Path  # noqa: E402

import yaml  # noqa: E402
from PIL import Image  # noqa: E402

from jwstcomp import compose, config  # noqa: E402
from jwstcomp.colour import hue_deg, hue_distance  # noqa: E402
from jwstcomp.palette import Palette  # noqa: E402
from jwstcomp.filters import FILTERS  # noqa: E402


def write_config(target: Path, fname: str, data: dict) -> None:
    (target / fname).write_text(yaml.safe_dump(data, sort_keys=False))


def render_one(target: Path, fname: str):
    cfgs = {c.path.name: c for c in config.load_target_configs(target)}
    out = compose.render(cfgs[fname], target)
    return np.flipud(np.asarray(Image.open(out.png), dtype=np.float32) / 255.0)  # back to FITS rows


def test_all_layers_keep_filter_hue_where_alone(synthetic_target):
    align.align_target(synthetic_target)
    exps = fitsio.find_exposures(synthetic_target)
    write_config(synthetic_target, "config_all.yaml",
                 {"name": "all", "crop": "none", "layers": [{"file": f"{e.stem}_img.png"} for e in exps]})
    render_one(synthetic_target, "config_all.yaml")
    image, _, _ = layers.read_composite(layers.composite_path(synthetic_target, "all"))
    aligned = _aligned(synthetic_target)
    fps = {a.filter.name: np.isfinite(a.full_data()) for a in aligned.values()}
    pal = Palette.for_filters([a.filter for a in aligned.values()])
    visible = image.max(axis=2) > 1e-4
    checked = 0
    for name, fp in fps.items():
        alone = fp & visible
        for other, ofp in fps.items():
            if other != name:
                alone &= ~ofp
        if alone.sum() < 5:
            continue
        err = hue_distance(hue_deg(image[alone]), hue_deg(np.array(pal.colour(FILTERS[name]))))
        assert err.max() < 0.5, name  # exact in linear space
        checked += 1
    assert checked >= 2


def test_single_masked_layer_uses_palette_colour(synthetic_target):
    align.align_target(synthetic_target)
    miri = [e for e in fitsio.find_exposures(synthetic_target) if e.instrument == "MIRI"][0]
    write_config(synthetic_target, "config_miri.yaml",
                 {"name": "miri", "layers": [{"file": f"{miri.stem}_img.png", "mask": True}]})
    image = render_one(synthetic_target, "config_miri.yaml")
    visible = image.max(axis=2) >= 0.1
    assert visible.sum() > 20
    pal = Palette.for_filters([a.filter for a in _aligned(synthetic_target).values()])
    assert pal.filters[-1].name == "F1130W"  # the longest filter present → red
    err = hue_distance(hue_deg(image[visible]), hue_deg(np.array(pal.colour(FILTERS["F1130W"]))))
    assert err.max() < 5.0


# ---- User Story 2: composites as full-precision sources -----------------------------


def test_chain_from_linear_composites_matches_direct_render(synthetic_target):
    """nircam → background → full renders from linear composites, matching a direct render."""
    align.align_target(synthetic_target)
    exps = fitsio.find_exposures(synthetic_target)
    nircam = [e for e in exps if e.instrument == "NIRCAM"]
    miri = [e for e in exps if e.instrument == "MIRI"]
    write_config(synthetic_target, "config_nircam.yaml",
                 {"name": "nircam", "crop": "none", "layers": [{"file": e.stem} for e in nircam]})
    write_config(synthetic_target, "config.yaml",
                 {"name": "full", "crop": "none", "layers": [{"file": "nircam.png", "blend": "normal"}]
                  + [{"file": e.stem, "blend": "add"} for e in miri]})
    write_config(synthetic_target, "config_direct.yaml",
                 {"name": "direct", "crop": "none", "layers": [{"file": e.stem} for e in nircam]})
    cfgs = config.order_configs(config.load_target_configs(synthetic_target))
    assert [c.name for c in cfgs].index("nircam") < [c.name for c in cfgs].index("full")
    by_name = {c.name: c for c in cfgs}
    compose.render(by_name["nircam"], synthetic_target)
    compose.render(by_name["direct"], synthetic_target)
    compose.render(by_name["full"], synthetic_target)

    nir, _, _ = layers.read_composite(layers.composite_path(synthetic_target, "nircam"))
    direct, _, _ = layers.read_composite(layers.composite_path(synthetic_target, "direct"))
    np.testing.assert_allclose(nir, direct, rtol=1e-6)  # stored composite == recomputed

    full, fp, _ = layers.read_composite(layers.composite_path(synthetic_target, "full"))
    miri_fp = np.isfinite(_aligned(synthetic_target)[miri[0].stem].full_data())
    outside = fp & ~miri_fp
    # where MIRI adds nothing, the full image is the NIRCam composite (up to one global scale)
    ratio = full[outside].sum() / nir[outside].sum()
    np.testing.assert_allclose(full[outside], nir[outside] * ratio, rtol=1e-4, atol=1e-6)


def test_crops_and_mixed_crop_chain(synthetic_target):
    """crop: nircam frames the NIRCam data; a 'none' config can use a cropped composite."""
    align.align_target(synthetic_target)
    exps = fitsio.find_exposures(synthetic_target)
    nircam = [e for e in exps if e.instrument == "NIRCAM"]
    infos = layers.target_layers(synthetic_target)
    nir_box = infos[0].data_box
    for i in infos:
        if i.instrument == "NIRCAM":
            b = i.data_box
            nir_box = (slice(min(nir_box[0].start, b[0].start), max(nir_box[0].stop, b[0].stop)),
                       slice(min(nir_box[1].start, b[1].start), max(nir_box[1].stop, b[1].stop)))
    grid = infos[0].grid_shape
    write_config(synthetic_target, "config_nircam.yaml",
                 {"name": "nircam", "layers": [{"file": e.stem} for e in nircam]})
    write_config(synthetic_target, "config_wide.yaml",
                 {"name": "wide", "crop": "none", "layers": [{"file": "nircam", "blend": "normal"}]})
    cfgs = {c.name: c for c in config.load_target_configs(synthetic_target)}
    compose.render(cfgs["nircam"], synthetic_target)
    compose.render(cfgs["wide"], synthetic_target)
    nir, nfp, _ = layers.read_composite(layers.composite_path(synthetic_target, "nircam"))
    (oy, ox), g = layers.composite_placement(layers.composite_path(synthetic_target, "nircam"))
    assert (oy, ox) == (nir_box[0].start, nir_box[1].start) and tuple(g) == tuple(grid)
    assert nir.shape[:2] == (nir_box[0].stop - nir_box[0].start, nir_box[1].stop - nir_box[1].start)
    wide, wfp, _ = layers.read_composite(layers.composite_path(synthetic_target, "wide"))
    assert wide.shape[:2] == tuple(grid)
    assert not wfp[: nir_box[0].start].any() and wfp[nir_box].sum() == nfp.sum()
    inside = wide[nir_box]
    ratio = inside[nfp].sum() / nir[nfp].sum()
    np.testing.assert_allclose(inside[nfp], nir[nfp] * ratio, rtol=1e-4, atol=1e-7)
    png = np.asarray(Image.open(synthetic_target / "nircam.png"))
    assert png.shape[:2] == nir.shape[:2]
