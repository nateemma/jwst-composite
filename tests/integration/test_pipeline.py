"""User Story 3: one command, incremental runs, safe configs (acceptance scenarios 1–6)."""

import os
import time

import pytest
from PIL import Image

from jwstcomp import cli, layers, pipeline


def run(*args):
    return cli.main(["run", *map(str, args), "-q"])


def mtimes(target):
    return {p: p.stat().st_mtime_ns for p in target.rglob("*") if p.is_file()}


def bump(path):
    t = time.time() + 5
    os.utime(path, (t, t))


def test_full_run_then_noop(synthetic_target):
    assert run(synthetic_target) == 0
    for name in ("nircam", "composite", "background", "SYNTH_full_01"):
        assert (synthetic_target / f"{name}.png").exists(), name
    before = mtimes(synthetic_target)
    t0 = time.monotonic()
    assert run(synthetic_target) == 0
    assert time.monotonic() - t0 < 10  # SC-004
    assert mtimes(synthetic_target) == before  # nothing recomputed or rewritten


def test_config_edit_rerenders_only_dependants(synthetic_target):
    run(synthetic_target)
    before = mtimes(synthetic_target)
    bump(synthetic_target / "config_background.yaml")
    run(synthetic_target)
    after = mtimes(synthetic_target)
    changed = {p.name for p in after if after[p] != before.get(p)}
    assert "background.png" in changed and "SYNTH_full_01.png" in changed
    assert "nircam.png" not in changed and "composite.png" not in changed
    assert not any(p.parent.name == "aligned" for p in after if after[p] != before.get(p))


def test_generated_configs_not_overwritten(synthetic_target):
    run(synthetic_target, "--steps", "configs")
    cfg = synthetic_target / "config_background.yaml"
    cfg.write_text(cfg.read_text().replace("opacity: 0.4", "opacity: 0.3"))
    run(synthetic_target, "--steps", "configs")
    assert "opacity: 0.3" in cfg.read_text()
    run(synthetic_target, "--steps", "configs", "--force")
    assert "opacity: 0.3" not in cfg.read_text()


def test_steps_subset(synthetic_target):
    assert run(synthetic_target, "--steps", "configs") == 0
    assert not (synthetic_target / "aligned").exists()
    assert not list(synthetic_target.glob("*.png"))
    assert run(synthetic_target, "--steps", "compose") == 0  # nothing aligned yet: skipped
    assert not list(synthetic_target.glob("*.png"))


def test_invalid_config_aborts_before_any_work(synthetic_target, capsys):
    (synthetic_target / "config_bad.yaml").write_text(
        "name: bad\nlayers:\n- {file: nircam.png, blend: scren}\n")
    t0 = time.monotonic()
    assert run(synthetic_target) == 2
    assert time.monotonic() - t0 < 5  # SC-006
    err = capsys.readouterr().err
    assert "scren" in err and "layer 1" in err and "screen" in err
    assert not (synthetic_target / "aligned").exists()
    assert not (synthetic_target / "config_nircam.yaml").exists()  # nothing written


def test_select_config_includes_dependencies(synthetic_target):
    run(synthetic_target, "--steps", "align,configs")
    assert run(synthetic_target, "--steps", "compose", "--config", "config.yaml") == 0
    names = {p.name for p in synthetic_target.glob("*.png")}
    assert names == {"nircam.png", "background.png", "SYNTH_full_01.png"}


def test_preview_outputs(synthetic_target):
    assert run(synthetic_target, "--preview", "2") == 0
    full = synthetic_target / "SYNTH_full_01_preview.png"
    assert full.exists()
    assert layers.composite_path(synthetic_target, "background", 2).exists()
    assert not (synthetic_target / "SYNTH_full_01.png").exists()
    with Image.open(full) as im:
        assert im.width < 40


def test_interrupted_render_leaves_no_output(synthetic_target, monkeypatch):
    run(synthetic_target, "--steps", "align,configs")
    from jwstcomp import compose

    def boom(*a, **k):
        raise RuntimeError("interrupted")

    monkeypatch.setattr(compose.Image.Image, "save", boom)
    assert run(synthetic_target, "--steps", "compose") == 1
    assert not list(synthetic_target.glob("*.png"))
    assert not list(synthetic_target.glob(".*.tmp"))


def test_all_flag_and_check(synthetic_target, monkeypatch, capsys):
    monkeypatch.chdir(synthetic_target.parent)
    assert pipeline.discover_targets() == [synthetic_target.relative_to(synthetic_target.parent)]
    assert cli.main(["check", "--all"]) == 0
    out = capsys.readouterr().out
    assert "align: out of date" in out and "would write" in out


def test_cli_rejects_bad_arguments(synthetic_target):
    with pytest.raises(SystemExit):
        run(synthetic_target, "--steps", "bogus")
    with pytest.raises(SystemExit):
        run(synthetic_target, "--preview", "1")
