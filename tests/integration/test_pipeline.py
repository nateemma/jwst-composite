"""The fixed flow from the command line: incremental runs, settings, safety."""

import os
import time

import numpy as np
import pytest
from PIL import Image

from jwstcomp import cli, layers, merge, pipeline


def run(*args):
    return cli.main(["run", *map(str, args), "-q"])


def mtimes(target):
    return {p: p.stat().st_mtime_ns for p in target.rglob("*") if p.is_file()}


def changed_names(before, after):
    return {(p.parent.name, p.name) for p in after if after[p] != before.get(p)}


def settings_file(target, text):
    path = target / "jwstcomp.yaml"
    path.write_text(text)
    return path


def test_full_run_then_noop(synthetic_target):
    assert run(synthetic_target) == 0
    assert (synthetic_target / "background.png").exists()
    assert (synthetic_target / "composite.png").exists()
    assert merge.merged_path(synthetic_target, "F1130W").exists()
    assert not list(synthetic_target.glob("*.yaml"))  # nothing to configure, nothing written
    before = mtimes(synthetic_target)
    t0 = time.monotonic()
    assert run(synthetic_target) == 0
    assert time.monotonic() - t0 < 10
    assert mtimes(synthetic_target) == before  # every step up to date


def test_check_reports_steps(synthetic_target, capsys):
    assert cli.main(["check", str(synthetic_target)]) == 0
    out = capsys.readouterr().out
    assert "align: out of date" in out and "compose: out of date" in out
    run(synthetic_target)
    assert cli.main(["check", str(synthetic_target)]) == 0
    out = capsys.readouterr().out
    assert "align: up-to-date" in out and "merge: up-to-date" in out and "compose: up-to-date" in out


def test_weight_change_reruns_compose_only(synthetic_target):
    run(synthetic_target)
    before = mtimes(synthetic_target)
    settings_file(synthetic_target, "filter_weight: {F200W: 0.5}\n")
    assert run(synthetic_target) == 0
    names = changed_names(before, mtimes(synthetic_target))
    assert ("SYNTH", "composite.png") in names and ("SYNTH", "background.png") in names
    assert not any(parent in ("aligned", "merged") for parent, _ in names)


def test_weight_halves_background_contribution(synthetic_target):
    from jwstcomp import compose, fitsio, settings
    run(synthetic_target, "--steps", "align,merge")
    exps = fitsio.find_exposures(synthetic_target)
    s1 = settings.parse({"crop": "none"}, exps)
    s2 = settings.parse({"crop": "none", "filter_weight": {"F200W": 0.5, "F444W": 0.5}}, exps)
    g1, g2 = settings.filter_groups(exps, s1), settings.filter_groups(exps, s2)
    frame = compose.frame_for(synthetic_target, g1, "none")
    pal = settings.palette(g1, s1)
    a1 = np.zeros((3, *frame.shape), np.float32)
    a2 = np.zeros_like(a1)
    fp = np.zeros(frame.shape, bool)
    compose._accumulate(a1, fp, compose.background_groups(g1), synthetic_target, None, frame, pal)
    compose._accumulate(a2, fp, compose.background_groups(g2), synthetic_target, None, frame, pal)
    np.testing.assert_allclose(a2, a1 * 0.5, rtol=1e-6)


def test_exclusion_rebuilds_that_filter_and_compose_not_align(synthetic_target):
    run(synthetic_target)
    before = mtimes(synthetic_target)
    settings_file(synthetic_target, "exclude: [jw09999-o003_t002_miri_f1130w]\n")
    assert run(synthetic_target) == 0
    names = changed_names(before, mtimes(synthetic_target))
    assert ("merged", "F1130W.fits") in names
    assert ("merged", "F200W.fits") not in names
    assert ("SYNTH", "composite.png") in names
    assert not any(parent == "aligned" for parent, _ in names)
    merged = layers.read_layer(merge.merged_path(synthetic_target, "F1130W")).full_data()
    only = layers.read_layer(layers.aligned_path(synthetic_target, "jw09999-o002_t001_miri_f1130w")).full_data()
    np.testing.assert_allclose(merged, only, rtol=1e-6, equal_nan=True)


def test_invalid_settings_abort_before_any_work(synthetic_target, capsys):
    path = settings_file(synthetic_target, "exclude: [nope]\ncolour_strenght: 2\n")
    text = path.read_text()
    t0 = time.monotonic()
    assert run(synthetic_target) == 2
    assert time.monotonic() - t0 < 5
    err = capsys.readouterr().err
    assert "'nope' is not a file or filter" in err and "colour_strenght" in err
    assert not (synthetic_target / "aligned").exists()
    assert path.read_text() == text


def test_legacy_configs_ignored_with_warning_and_untouched(synthetic_target):
    cfg = synthetic_target / "config.yaml"
    cfg.write_text("name: old\nlayers:\n- {file: x}\n")
    text = cfg.read_text()
    plan = pipeline.prepare(synthetic_target)
    assert len(plan.warnings) == 1 and "config.yaml" in plan.warnings[0]
    assert run(synthetic_target) == 0
    assert cfg.read_text() == text
    assert not (synthetic_target / "old.png").exists()


def test_steps_subset(synthetic_target):
    assert run(synthetic_target, "--steps", "merge,compose") == 0  # nothing aligned: skipped
    assert not list(synthetic_target.glob("*.png"))
    assert run(synthetic_target, "--steps", "align") == 0
    assert not (synthetic_target / "aligned" / "merged").exists()
    assert run(synthetic_target, "--steps", "compose") == 0  # nothing merged: skipped
    assert not list(synthetic_target.glob("*.png"))
    assert run(synthetic_target, "--steps", "merge,compose") == 0
    assert (synthetic_target / "composite.png").exists()


def test_preview_outputs(synthetic_target):
    assert run(synthetic_target, "--preview", "2") == 0
    png = synthetic_target / "composite_preview.png"
    assert png.exists() and (synthetic_target / "background_preview.png").exists()
    assert merge.merged_path(synthetic_target, "F1130W", 2).exists()
    assert not (synthetic_target / "composite.png").exists()
    with Image.open(png) as im:
        assert im.width < 40


def test_interrupted_render_leaves_no_composite(synthetic_target, monkeypatch):
    run(synthetic_target, "--steps", "align,merge")
    from jwstcomp import compose

    def boom(*a, **k):
        raise RuntimeError("interrupted")

    monkeypatch.setattr(compose.Image.Image, "save", boom)
    assert run(synthetic_target, "--steps", "compose") == 1
    assert not list(synthetic_target.glob("*.png"))
    assert not list(synthetic_target.rglob(".*.tmp"))
    monkeypatch.undo()
    plan = pipeline.prepare(synthetic_target)
    assert dict(pipeline.run(plan, ("compose",)))["compose"].startswith("ran")  # not up to date


def test_all_flag(synthetic_target, monkeypatch):
    monkeypatch.chdir(synthetic_target.parent)
    assert pipeline.discover_targets() == [synthetic_target.relative_to(synthetic_target.parent)]


def test_cli_rejects_removed_and_bad_arguments(synthetic_target, capsys):
    for args in (("--steps", "bogus"), ("--preview", "1"), ("--config", "x"), ("--steps", "configs")):
        with pytest.raises(SystemExit):
            run(synthetic_target, *args)
    assert "jwstcomp.yaml" in capsys.readouterr().err  # the 'configs' step names its replacement


def test_parallel_and_serial_give_identical_images(synthetic_target, tmp_path):
    import shutil
    other = tmp_path / "copy" / synthetic_target.name
    shutil.copytree(synthetic_target, other)
    assert run(synthetic_target, "-j", "1") == 0
    assert run(other, "-j", "4") == 0
    for png in sorted(synthetic_target.glob("*.png")):
        np.testing.assert_array_equal(np.asarray(Image.open(png)), np.asarray(Image.open(other / png.name)))


def test_filters_command_shows_target_palette_after_exclusions(synthetic_target, capsys):
    assert cli.main(["filters", str(synthetic_target)]) == 0
    lines = [l for l in capsys.readouterr().out.splitlines() if l.startswith("F")]
    assert [l.split()[0] for l in lines] == ["F200W", "F444W", "F1130W"]
    assert "(0.40, 0.40, 1.00)" in lines[0] and "(1.00, 0.40, 0.40)" in lines[1]  # NIRCam blue → red, paler
    assert "overlay" in lines[2] and "(1.00, 0.63, 0.15)" in lines[2]  # one MIRI filter: orange
    settings_file(synthetic_target, "exclude: [F444W]\n")
    assert cli.main(["filters", str(synthetic_target)]) == 0
    lines = [l for l in capsys.readouterr().out.splitlines() if l.startswith("F")]
    assert [l.split()[0] for l in lines] == ["F200W", "F1130W"]
    assert cli.main(["filters", str(synthetic_target / "nope")]) == 2


def test_compose_alone_refuses_stale_merged_layers(synthetic_target):
    assert run(synthetic_target) == 0
    before = mtimes(synthetic_target)
    later = time.time() + 5
    for p in (synthetic_target / "aligned").glob("*.fits"):  # aligned layers newer than merges
        os.utime(p, (later, later))
    plan = pipeline.prepare(synthetic_target)
    status = dict(pipeline.run(plan, ("compose",), force=True))
    assert status["compose"].startswith("skipped (merged layers are out of date")
    assert (synthetic_target / "composite.png").stat().st_mtime_ns == before[synthetic_target / "composite.png"]
    status = dict(pipeline.run(plan, ("merge", "compose")))
    assert status["merge"].startswith("ran") and status["compose"].startswith("ran")


def test_merge_alone_refuses_stale_aligned_layers(synthetic_target, monkeypatch):
    assert run(synthetic_target) == 0
    monkeypatch.setattr(pipeline.align, "compute_fingerprint", lambda exps: "changed")
    status = dict(pipeline.run(pipeline.prepare(synthetic_target), ("merge", "compose")))
    assert status["merge"].startswith("skipped (aligned layers are out of date")
    assert "compose" not in status
