# Implementation Plan: Fixed LRGB Pipeline with Same-Filter Merging

**Branch**: `main` (no feature branch) | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-lrgb-tile-merge/spec.md`

## Summary

Replace the per-file layer-config pipeline with one fixed flow: `align` (unchanged apart from
dropping segmentation masks) → `merge` (one exposure- and edge-weighted layer per filter,
research R4) → `compose` (background = NIRCam filters added in palette colours; composite = LRGB:
background brightness, all-filter chromaticity weighted by colour signal, research R1–R3). An
optional `jwstcomp.yaml` per target holds exclusions, filter weights and tuning (R6). Layer
configs, blend modes, gating and segmentation masks are deleted (R8).

## Technical Context

**Language/Version**: Python ≥ 3.11 (uv-managed `.venv`)

**Primary Dependencies**: numpy, scipy, astropy, reproject, pysiaf, pyyaml, pillow (no new ones)

**Storage**: FITS under `<target>/aligned/`, `aligned/merged/`, `composites/`; PNG outputs in the
target directory

**Testing**: pytest (`tests/unit`, `tests/integration`, synthetic target fixture)

**Target Platform**: macOS / Linux workstation

**Project Type**: library + CLI (`jwstcomp`)

**Performance Goals**: compose ≤ previous nircam + background + composite renders (SC-007);
merge and compose skipped when up to date

**Constraints**: CassiopeiaA mosaic 17 784 × 17 167 px; merge ≈ 12 B per union-box pixel per
filter; compose ≈ 32 B/px of the frame (R7)

**Scale/Scope**: 14 targets; up to 43 files and 12 filters per target

## Constitution Check

*Constitution v1.2.0.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Colour Fidelity | PASS | Palette unchanged; colour = additive sum of palette colours; LRGB applied as chromaticity at constant luminance, strength mix and saturation bound as allowed by v1.2.0. No masks at all. |
| II. Linear Float Data Path | PASS | Merged layers float32 FITS; background and composite combined linearly; one display stretch per output image; background luminance is used linearly. |
| III. Single Source of Filter Truth | PASS | Filter groups from exposure headers via the filter table; settings name filters, never define them. |
| IV. Modular Library, Thin CLI | PASS | New `settings.py`, `merge.py`, `lrgb.py`; `compose.py` simplified; `config.py`, `blend.py`, `masks.py` and dead mask code removed. |
| V. Reproducible, Non-Destructive | PASS (wording updated) | Settings file and old configs never written or deleted; steps fingerprinted and skipped when up to date; settings validated before any work. Principle V's "configs … blend modes" wording and VI's list of pure functions refer to removed code: updated in v1.2.0 alongside the LRGB clause (same-day amendment, not yet committed). |
| VI. Tested Image Maths | PASS | Property tests for merge and LRGB maths; integration test of the full flow; before/after renders (FR-019). |

Post-design re-check: PASS. Complexity Tracking: none.

## Project Structure

### Documentation (this feature)

```text
specs/002-lrgb-tile-merge/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/settings.md, contracts/cli.md
├── checklists/requirements.md
└── validation.md
```

### Source Code

```text
src/jwstcomp/
├── settings.py   # NEW: load/validate jwstcomp.yaml → Settings; filter groups; legacy-config warning
├── merge.py      # NEW: weights, taper, merge_layers, build/up-to-date per filter
├── lrgb.py       # NEW: strength map, chroma gain, in-place combine (pure)
├── compose.py    # REWRITTEN: frame, background + colour accumulation, LRGB, outputs, RENDERFP
├── pipeline.py   # steps align → merge → compose; prepare validates settings
├── cli.py        # steps/options per contracts/cli.md
├── align.py      # segmentation reprojection removed
├── layers.py     # mask removed, FORMAT_VERSION 4, extra header cards on write
├── config.py, blend.py, masks.py   # DELETED
└── fields.py, fitsio.py, filters.py, palette.py, colour.py, stretch.py, resources.py  # kept

tests/
├── unit/test_settings.py, test_merge.py, test_lrgb.py      # NEW
├── unit/test_config.py, test_blend.py, test_masks.py       # DELETED
├── integration/test_legacy_configs.py                      # DELETED
└── integration/test_pipeline.py, test_synthetic_target.py  # REWRITTEN for the fixed flow
```

**Structure Decision**: single package; three small new modules hold the new maths and
settings; compose and pipeline get simpler.

## Complexity Tracking

None.
