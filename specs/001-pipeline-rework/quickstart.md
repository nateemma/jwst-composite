# Quickstart: Validating the Pipeline Rework

## Prerequisites

- macOS, Python ≥ 3.11, `uv`.
- At least one target directory with `*_i2d.fits` (and ideally `*_segm.fits`) files. NGC628 is the
  reference target (14 exposures, NIRCam + MIRI).

## Setup

```sh
cd <repo>
uv venv && source .venv/bin/activate
uv pip install -e '.[dev]'
```

## 1. Automated tests (SC-008, FR-022, FR-023)

```sh
pytest
```

Expected: all pass in under a minute, including the colour-property tests (hue preserved on black,
stretch preserves ratios, binary masks) and the synthetic end-to-end target.

## 2. Config compatibility (SC-006, SC-007)

```sh
jwstcomp check --all
```

Expected: every existing config is valid (exit 0), with legacy-mapping warnings only. Then
introduce a typo (`blend: scren`) in a copy and confirm `check` exits 2 within seconds, naming the
layer and listing valid modes.

## 3. Full run on the reference target (US1, US2)

```sh
jwstcomp run NGC628
```

Expected: `align` runs once (slow), `configs` creates `config_nircam.yaml` and
`config_composite.yaml` and leaves the existing two configs untouched, `compose` renders
`nircam.png`, `composite.png`, `background.png` and `NGC628_full_01.png`.

Check colour (SC-001, SC-002):

```sh
python tools/colour_report.py baseline/NGC628_full_01.png NGC628/NGC628_full_01.png
```

(Copy the old render to `baseline/` before running.) Expected: brown fraction down by ≥ 75%;
visually, MIRI emission reads as the table colours rather than brown. Save the side-by-side
image the tool writes for the commit/PR (Principle VI).

## 4. Incremental behaviour (SC-004, SC-005)

```sh
jwstcomp run NGC628                 # everything up-to-date, < 10 s
# edit NGC628/config.yaml (change an opacity)
jwstcomp run NGC628                 # only the full_01 composite re-renders
jwstcomp run NGC628 --preview 8 --config config.yaml   # fast preview
```

## 5. Batch

```sh
jwstcomp run --all --steps configs,compose
```

Expected: every target with aligned layers renders; targets without them report
`compose: skipped (run align first)`.
