# Implementation Plan: Pipeline Rework — Colour Fidelity and Architecture Cleanup

**Branch**: `001-pipeline-rework` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-pipeline-rework/spec.md`

## Summary

Replace the six-script pipeline with an importable `jwstcomp` package and one `jwstcomp` command.
Colour is rebuilt on an additive model: each filter contributes `intensity × table colour`, layers
combine in un-stretched float space with a reduced set of hue-safe blend modes, and a single
Lupton-style asinh stretch maps the result to display values while keeping each pixel's colour
ratios. Segmentation masks become binary. Intermediates become lossless-compressed float32 FITS
carrying the mosaic WCS. Existing configs load through a legacy-mapping layer (old hue-mixing
modes become `screen`). Steps skip themselves when up to date, and configs are validated before
any slow work. See [research.md](research.md) for every decision.

## Technical Context

**Language/Version**: Python ≥ 3.11 (developed on 3.12)

**Primary Dependencies**: numpy, scipy, astropy, reproject, pyyaml, pillow (dev: pytest; optional
`experiments` extra: matplotlib)

**Storage**: Files in each target directory: FITS inputs (read-only), `aligned/*.fits`,
`composites/*.fits`, `config*.yaml`, output PNGs

**Testing**: pytest: unit tests on synthetic arrays, one synthetic end-to-end target

**Target Platform**: macOS (Apple Silicon, 64 GB RAM); nothing platform-specific

**Project Type**: Python library + CLI

**Performance Goals**: no-op re-run < 10 s per target; config validation < 5 s; preview
(`--preview 8`) of NGC628 < 60 s; full alignment no slower than today

**Constraints**: peak memory ≈ 10–12 GB for a 315 Mpx mosaic; 116 GB free disk (lossless
compression, one target at a time); raw data read-only

**Scale/Scope**: 14 targets, 8–46 exposures each, 31 existing configs; ~1,500 lines of new
library code replacing ~7,000 lines

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How the design satisfies it |
|-----------|--------|-----------------------------|
| I. Colour Fidelity | ✅ | Table colour × intensity; additive/screen combination; ratio-preserving stretch; binary masks; no per-channel clipping (R1–R3). |
| II. Linear Float Data Path | ✅ | float32 FITS intermediates; one stretch at the end; no per-layer renormalisation (R1, R4, R5). |
| III. Single Source of Filter Truth | ✅ | One `FILTERS` table; header first, file name fallback; unknown filter → warning + grey (R9). |
| IV. Modular Library, Thin CLI | ✅ | `src/jwstcomp` modules with one-way dependencies, no import-time work, one CLI; legacy code moved out (R12, R13). |
| V. Reproducible and Non-Destructive | ✅ | Fingerprints + mtime checks, atomic writes, configs never overwritten without `--force`, validation first (R6). |
| VI. Tested Image Maths | ✅ | pytest property tests + synthetic end-to-end; before/after NGC628 render via `tools/colour_report.py` (R14). |
| Technical Constraints | ✅ | `pyproject.toml`; unused deps dropped; per-layer processing; `--preview`; `logging`. |

No violations; Complexity Tracking not needed.

**Post-design re-check**: Contracts and data model introduce no new dependencies or global state.
One intentional behaviour change (legacy hue-mixing configs render differently) is required by
Principle I and recorded in the spec's Assumptions. ✅

## Project Structure

### Documentation (this feature)

```text
specs/001-pipeline-rework/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── cli.md
│   └── layer-config.md
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
pyproject.toml
run_pipeline.sh               # wrapper: jwstcomp run "$1"
src/jwstcomp/
├── __init__.py               # version only
├── __main__.py               # python -m jwstcomp
├── cli.py                    # argparse, logging setup, exit codes
├── filters.py                # Filter, FILTERS table, lookup()
├── fitsio.py                 # Exposure, find_exposures(), read_data()
├── stretch.py                # clip_scale(), lupton_asinh(), block_reduce()
├── colour.py                 # colourise(), luminance(), resolve_colour()
├── masks.py                  # binary_mask(), feather()
├── blend.py                  # BlendMode registry, apply_layer()
├── layers.py                 # AlignedLayer read/write (compressed FITS), atomic writes
├── align.py                  # MosaicGrid, fingerprint, align_target()
├── config.py                 # CompositeConfig/LayerSpec, load/validate, legacy map, generate
├── compose.py                # render(config), dependency order, PNG + linear output
└── pipeline.py               # step orchestration, up-to-date checks, target discovery
tests/
├── unit/                     # one file per module
└── integration/test_synthetic_target.py
tools/
└── colour_report.py          # brown fraction + side-by-side before/after
experiments/
└── legacy/                   # all previous *.py and batch scripts, unchanged
```

Module dependencies flow one way:
`filters, stretch, masks` → `colour, blend` → `fitsio, layers` → `align, config` → `compose` →
`pipeline` → `cli`.

**Structure Decision**: Single Python project with `src/` layout; tests split into unit and
integration; legacy scripts preserved under `experiments/legacy/` rather than deleted so the old
behaviour can still be reproduced for comparison.

## Complexity Tracking

Not applicable: no constitution violations.
