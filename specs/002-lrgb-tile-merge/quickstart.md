# Quickstart / Validation: fixed LRGB flow

Prerequisites: `.venv` installed (`uv pip install --python .venv -e ".[dev]"`); CassiopeiaA,
Cartwheel and NGC628 downloaded.

## 1. Tests

```sh
.venv/bin/pytest -q          # all pass, < 1 minute (SC-008)
```

## 2. Run a target with no settings

```sh
.venv/bin/jwstcomp run CassiopeiaA --preview 4    # quick look
.venv/bin/jwstcomp run CassiopeiaA                # full resolution
.venv/bin/jwstcomp run CassiopeiaA                # second run: every step up-to-date (SC-005)
```

Expected: a warning that `config*.yaml` files are ignored; `aligned/merged/` holds 12 filter
layers; `background.png` and `composite.png` are written; no YAML is created.

## 3. Settings

Create `CassiopeiaA/jwstcomp.yaml` with `filter_weight: {F2550W: 0.5}` and re-run: `merge` is
up to date, `compose` reruns. Add `exclude: [F2550W]`: `merge` reports nothing to rebuild for
the other filters, `compose` reruns, and F2550W is gone from `jwstcomp filters CassiopeiaA`.
Add an unknown key: `run` exits 2 before doing anything. Delete the file afterwards.

## 4. Measurements (SC-001 – SC-004, SC-007)

```sh
.venv/bin/python experiments/lrgb_check.py CassiopeiaA
```

Reports luminance agreement (composite vs background), dark/white pixel shares (composite,
background, previous `composite.png` if kept as `composite_masked.png`), F770W overlap vs
single-file medians, and the compose time.

## 5. Before/after (FR-019, SC-006)

Before the first new run of each target, copy its current `composite.png` to
`composite_masked.png`. After the run, build side-by-side images (masked vs new) for
CassiopeiaA, Cartwheel and NGC628 and record them with the measurements in `validation.md`. The
owner accepts them before the remaining targets are re-run.
