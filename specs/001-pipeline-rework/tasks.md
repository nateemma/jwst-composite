---

description: "Task list for the pipeline rework"
---

# Tasks: Pipeline Rework — Colour Fidelity and Architecture Cleanup

**Input**: Design documents from `/specs/001-pipeline-rework/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Required. FR-023 and Constitution Principle VI call for automated tests of the image maths.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested
independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story the task belongs to (US1–US4)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Package skeleton and environment

- [X] T001 Create `pyproject.toml` (setuptools, `src/` layout, Python ≥ 3.11, deps numpy/scipy/astropy/reproject/pyyaml/pillow, extras `dev` = pytest and `experiments` = matplotlib, console script `jwstcomp = jwstcomp.cli:main`, pytest `testpaths = ["tests"]`) per research.md R12
- [X] T002 Create package skeleton `src/jwstcomp/__init__.py` (version only) and `src/jwstcomp/__main__.py` (calls `cli.main()`), plus `tests/unit/`, `tests/integration/`, `tests/conftest.py`
- [X] T003 Add `.venv/` and `.pytest_cache/` to `.gitignore`; create the environment with `uv venv && uv pip install -e '.[dev]'`
- [X] T004 [P] Build a synthetic-target fixture in `tests/conftest.py`: writes two or three 64×64 `*_i2d.fits` files (NIRCam F200W, F444W and MIRI F1130W) with overlapping TAN WCS, `SCI` extension, `FILTER`/`INSTRUME` headers, a NaN hole inside one footprint, and matching `*_segm.fits` label maps with label IDs 1–40

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Filter table, FITS input, aligned-layer storage and alignment, which every story needs

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T005 [P] Implement `Filter` and the single `FILTERS` table (values copied from the legacy `FilterUtils.py` `jwst_filters` table, F150W2 typo fixed) and `lookup()` with CLEAR-/BRIGHTSKY normalisation and unknown-filter fallback in `src/jwstcomp/filters.py` per data-model.md `Filter.name`, `Filter.instrument`, `Filter.wavelength_nm`, `Filter.colour` and research.md R9
- [X] T006 [P] Tests for filter lookup (all table names, `clear-f200w`, `F560W-BRIGHTSKY`, unknown → warning + grey, every colour valid) in `tests/unit/test_filters.py`
- [X] T007 [P] Implement `clip_scale(data, lo, hi)` mapping lo→0 and hi→1 with clipping, and `block_reduce(arr, n)` (NaN-aware mean) in `src/jwstcomp/stretch.py` per research.md R5 (FR-009)
- [X] T008 [P] Implement `binary_mask(labels)` (label > 0) and `feather(mask, pixels)` returning uint8 0–255 in `src/jwstcomp/masks.py` per research.md R3
- [X] T009 [P] Tests for `clip_scale`, `block_reduce`, `binary_mask`, `feather` (every label 1–40 gives the same mask value — SC-003) in `tests/unit/test_stretch.py` and `tests/unit/test_masks.py`
- [X] T010 Implement `Exposure`, `find_exposures(target)` (header first, file name fallback; pairs `_segm`; sorted by pivot wavelength) and `read_data()` in `src/jwstcomp/fitsio.py` per data-model.md `Exposure.path`, `Exposure.segm_path`, `Exposure.filter`, `Exposure.stem`
- [X] T011 Implement `AlignedLayer` with `write_layer()` / `read_layer(path, preview=None)` using lossless tile-compressed float32 `SCI` + uint8 `MASK`, header WCS/filter/clip/fingerprint/format version, and an `atomic_write` helper (tmp + rename) in `src/jwstcomp/layers.py` per data-model.md `AlignedLayer.data`, `AlignedLayer.mask`, `AlignedLayer.clip`, `AlignedLayer.fingerprint` and research.md R4, R6
- [X] T012 [P] Tests for layer round-trip (values bit-identical, NaN preserved, mask preserved, preview block-reduces) and atomic write (no final file on simulated failure) in `tests/unit/test_layers.py`
- [X] T013 Implement `MosaicGrid`, `compute_fingerprint()`, per-filter clip statistics, and `align_target(target, force=False)` (finest pixel scale, `find_optimal_celestial_wcs`, bilinear `reproject_interp` for data cast to float32, nearest-neighbour for `segm` then `binary_mask` + `feather`, inside-holes → 1, outside → NaN, skip when fingerprints match) in `src/jwstcomp/align.py` per data-model.md `MosaicGrid.wcs`, `MosaicGrid.shape`, `MosaicGrid.fingerprint` and research.md R5, R6, R10
- [X] T014 Integration test: align the synthetic target, check every layer shares one grid (FR-011), values in 0–1, hole filled with 1, masks binary, and a second call is a no-op in `tests/integration/test_synthetic_target.py`

**Checkpoint**: Aligned float layers can be produced for any target

---

## Phase 3: User Story 1 - Composites show true filter colours (Priority: P1) 🎯 MVP

**Goal**: A config of aligned layers renders with each filter in its table colour, no brown

**Independent Test**: Render the synthetic target and NGC628's all-filter composite; hue of each
filter's isolated contribution is within 5° of its table colour (SC-001); brown fraction drops
(SC-002)

### Tests for User Story 1

- [X] T015 [P] [US1] Property tests: `colourise(I, c)` keeps hue of `c` at all I > 0; `lupton_asinh` preserves RGB ratios and never exceeds 1; layer on black keeps hue within 5° after stretch for every filter in `FILTERS` (SC-001) in `tests/unit/test_colour.py`
- [X] T016 [P] [US1] Blend tests for every mode in research.md R2: formulas, `α` weighting, `screen`/`add` never darker than base, blue-over-orange at 0.5 opacity with `screen` not darker and not less saturated than both inputs (acceptance scenario 5), gate threshold behaviour in `tests/unit/test_blend.py`

### Implementation for User Story 1

- [X] T017 [P] [US1] Implement `luminance()`, `colourise(intensity, colour)`, `resolve_colour(value, filter)` (filter name, `[r,g,b]`, `background`, `custom_cool`, matplotlib names → warning) in `src/jwstcomp/colour.py` per research.md R1, R8
- [X] T018 [P] [US1] Implement `lupton_asinh(rgb, footprint, soft, white_percentile)` with ratio-preserving clip-by-max in `src/jwstcomp/stretch.py` per research.md R1
- [X] T019 [P] [US1] Implement `BlendMode` registry (`add`, `screen`, `normal`, `lighten`, `darken`, `multiply`, `overlay`, `soft_light`, `subtract`) and `apply_layer(base, layer_rgb, alpha, mode, gate, gate_threshold)` in `src/jwstcomp/blend.py` per research.md R2
- [X] T020 [US1] Implement `CompositeConfig` / `LayerSpec` and a basic `load_config(path, target)` for aligned-layer sources (`file`, `color`, `colour`/`map`, `mask`, `opacity`, `blend`, `gate`/`mask_blacks`, `stretch`) in `src/jwstcomp/config.py` per data-model.md `CompositeConfig.name`, `CompositeConfig.default_blend`, `CompositeConfig.stretch`, `LayerSpec.source`, `LayerSpec.colour`, `LayerSpec.colourise`, `LayerSpec.mask`, `LayerSpec.opacity`, `LayerSpec.blend`, `LayerSpec.gate`, `LayerSpec.gate_threshold` and contracts/layer-config.md
- [X] T021 [US1] Implement `render(config, target, preview=None)`: load one layer at a time, colourise, weight by opacity × mask × footprint, `apply_layer`, single `lupton_asinh` at the end, write `<name>.png` (8-bit RGB, `flipud` so north is up) via atomic write in `src/jwstcomp/compose.py` per research.md R1, R10, R11
- [X] T022 [US1] Integration test: render an all-layers `add` config on the synthetic target; each filter-only region's hue is within 5° of its table colour in `tests/integration/test_synthetic_target.py`
- [X] T023 [US1] Implement `tools/colour_report.py`: brown fraction of one image (research.md R14), comparison of two images, and a side-by-side before/after PNG (downscaled)
- [X] T024 [US1] Validate on NGC628: copy old `NGC628/composite.png` and `NGC628/NGC628_full_01.png` to `baseline/NGC628/` (git-ignored), align NGC628, render an all-filters masked `add` config, run `tools/colour_report.py`, record results in `specs/001-pipeline-rework/validation.md`; tune default `soft`/`white_percentile` in `src/jwstcomp/config.py` if the image is too dark or too bright

**Checkpoint**: The colour defect is fixed for aligned-layer composites (MVP)

---

## Phase 4: User Story 2 - Faithful data handling between steps (Priority: P2)

**Goal**: Full precision everywhere, composites usable as layers without quantisation, single stretch

**Independent Test**: Precision and order-independence tests pass; NGC628 background → full chain
renders from linear composites

### Tests for User Story 2

- [X] T025 [P] [US2] Tests: an aligned layer with > 10,000 distinct faint levels keeps them through `write_layer`/`read_layer`; composing the same `add` layers in two orders gives identical output (acceptance scenarios 1–2); no renormalisation between layers in `tests/unit/test_precision.py`

### Implementation for User Story 2

- [X] T026 [US2] Write the un-stretched linear composite to `composites/<name>.fits` (float32 RGB cube, lossless compression, mosaic WCS, normalised so white-percentile luminance = 1) alongside the PNG in `src/jwstcomp/compose.py` per data-model.md Composite outputs and research.md R4
- [X] T027 [US2] Resolve composite sources (`nircam.png`, `background.png`, `composite.png`, `<name>.png`, `<name>`) to `composites/<name>.fits`, colourise composite luminance when `colour`/`map` is set, and build the dependency graph with topological ordering and cycle errors in `src/jwstcomp/config.py` and `src/jwstcomp/compose.py` per research.md R7
- [X] T028 [US2] Integration test: synthetic target renders `nircam` → `background` → full chain from linear composites; the full image matches rendering the same layers directly within float tolerance in `tests/integration/test_synthetic_target.py`
- [X] T029 [US2] Validate on NGC628: render `nircam`, `background` and `NGC628_full_01` with the existing (legacy) configs; compare with baseline via `tools/colour_report.py` (SC-002 ≥ 75% brown reduction); add results and the before/after image path to `specs/001-pipeline-rework/validation.md`

**Checkpoint**: The full NGC628 chain renders correctly from full-precision intermediates

---

## Phase 5: User Story 3 - One reliable command (Priority: P3)

**Goal**: `jwstcomp run/check/filters` with step selection, up-to-date skipping, safe configs,
validation first, legacy configs accepted

**Independent Test**: quickstart.md sections 2, 4 and 5

### Tests for User Story 3

- [X] T030 [P] [US3] Config tests: every legacy blend name maps per research.md R2 with a warning; `mask_blacks`/`map` accepted; unknown key, unknown blend, opacity 1.5, missing file, cycle each raise a clear error naming layer and value; `divide` errors with a suggestion in `tests/unit/test_config.py`
- [X] T031 [P] [US3] Load every existing `*/config*.yaml` in the repository (skipping targets without aligned data for file checks) to prove SC-007 in `tests/integration/test_legacy_configs.py`
- [X] T032 [P] [US3] Pipeline tests on the synthetic target: no-op re-run recomputes nothing; editing a config re-renders only that composite and its dependants; `--steps` runs only the named steps; generated configs are never overwritten without `force`; an interrupted write leaves no output (acceptance scenarios 1–6) in `tests/integration/test_pipeline.py`

### Implementation for User Story 3

- [X] T033 [US3] Complete config validation and legacy mapping (all errors collected before raising, warnings recorded on `CompositeConfig.warnings`) in `src/jwstcomp/config.py` per data-model.md `CompositeConfig` validation rules and contracts/layer-config.md
- [X] T034 [US3] Implement `generate_configs(target, force=False)` writing missing `config_nircam.yaml`, `config_composite.yaml`, `config_background.yaml`, `config.yaml` per contracts/layer-config.md "Generated configs" in `src/jwstcomp/config.py`
- [X] T035 [US3] Implement step orchestration in `src/jwstcomp/pipeline.py`: `run_target(target, steps, configs, force, preview)` with validate-everything-first, per-step status (`ran`/`up-to-date`/`skipped`/`failed`), compose up-to-date check by mtimes in dependency order, `--config` selection including dependencies, preview outputs `<name>_preview.png` / `composites/<name>_preview<N>.fits`, and `discover_targets()` for `--all` per research.md R6 and data-model.md pipeline steps
- [X] T036 [US3] Implement `src/jwstcomp/cli.py`: `run`, `check`, `filters` subcommands, logging setup (`-v`/`-q`), exit codes 0/1/2 per contracts/cli.md
- [X] T037 [US3] Validate on NGC628 and with `jwstcomp check --all`: record no-op re-run time (SC-004), config-edit re-run (SC-005), error latency (SC-006), preview time in `specs/001-pipeline-rework/validation.md`

**Checkpoint**: Day-to-day use goes through one command

---

## Phase 6: User Story 4 - Maintainable, tested codebase (Priority: P4)

**Goal**: Legacy code out of the main tree, docs accurate, no import side effects

**Independent Test**: `pytest` passes; import test passes; README walkthrough matches behaviour

- [X] T038 [P] [US4] Test that importing every `jwstcomp` module performs no file I/O, reads no `sys.argv` and starts no work (FR-022) in `tests/unit/test_imports.py`
- [X] T039 [US4] Move every top-level legacy `.py` (pipeline scripts, `*Utils.py`, `Test*.py`, `Try*.py`, `Plot*.py`, `View*.py`, `Check*.py`, PSD scripts, old composites) into `experiments/legacy/` with `git mv`; delete `genall.sh` and `process_subdirs.sh`; add `experiments/legacy/README.md` explaining how to run them
- [X] T040 [US4] Replace `run_pipeline.sh` with a wrapper that runs `jwstcomp run "$@"`
- [X] T041 [US4] Rewrite `README.md`: install, `jwstcomp run/check/filters`, steps and outputs, config format (from contracts/layer-config.md), colour model, legacy config mapping and visual changes, migration from old scripts, previews, tests (FR-025)
- [X] T042 [US4] Verify dependency hygiene: every import in `src/` is declared and every declared dependency is imported (FR-026); record in `specs/001-pipeline-rework/validation.md`

---

## Phase 6b: Palette and cropping (owner decisions after NGC628 validation)

**Goal**: Colours spread by wavelength rank within each target; outputs cropped to the NIRCam
area. Constitution v1.1.0.

- [X] T046 Amend the constitution (Principles I, III) for the rank palette via `/speckit-constitution`
- [X] T047 Update `spec.md` (Clarifications, FR-001, FR-027, SC-001) and `research.md` (R15)
- [X] T048 [P] Tests for `src/jwstcomp/palette.py` in `tests/unit/test_palette.py`: rank order blue→red, wavelength order preserved, interpolation of absent filters, single filter white, `table` palette
- [X] T049 Implement `src/jwstcomp/palette.py` and use it in `compose.py` for default colours and filter-name `colour:` overrides (resolved at render, not parse)
- [X] T050 Config keys `palette` (`rank` | `table`) and `crop` (`nircam` | `data` | `none`) in `src/jwstcomp/config.py`, validated with the valid values listed
- [X] T051 Record each aligned layer's data box (`DATAY0`, `DATAY1`, `DATAX0`, `DATAX1`) in `src/jwstcomp/layers.py`, with a fallback that computes it for older files; composites record their mosaic origin
- [X] T052 Compose only the config's frame in `src/jwstcomp/compose.py`; place layers and composites by mosaic position, clipped to the frame
- [X] T053 [P] Tests: frame selection, composites with different crops chaining, preview frames (`tests/unit/test_cutouts.py`, `tests/integration/`)
- [X] T054 `jwstcomp filters TARGET` prints the target's palette; README section on palettes and cropping
- [X] T055 Re-render NGC628 (full resolution), check SC-001/SC-002, record in `validation.md`

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T043 [P] Remove the Sync Impact Report comment from `.specify/memory/constitution.md` (per Spec Kit guidance) before the final commit
- [X] T044 Run the full quickstart.md validation; confirm `pytest` runs in under 1 minute (SC-008)
- [X] T045 Re-render remaining targets with existing aligned data only if time and disk allow (`jwstcomp run --all --steps configs,compose` reports `skipped (run align first)` for others); note results in `specs/001-pipeline-rework/validation.md`

---

## Dependencies & Execution Order

### Phase dependencies

- Setup (Phase 1) → Foundational (Phase 2) → user stories.
- US1 (Phase 3) depends only on Foundational.
- US2 (Phase 4) builds on US1's `compose.py` and `config.py`.
- US3 (Phase 5) builds on US2's composite sources and dependency graph.
- US4 (Phase 6): T038 any time after Phase 2; T039–T041 after US3 so the README describes the
  final CLI.
- Polish (Phase 7) last.

### Within each story

Tests are written first and must fail before the matching implementation task.

### Parallel opportunities

- Phase 1: T004 alongside T003.
- Phase 2: T005, T007, T008 in parallel; their tests T006, T009 in parallel; T012 after T011.
- US1: T015, T016 together; T017, T018, T019 together (three different files).
- US3: T030, T031, T032 together.
- US4: T038 in parallel with any US3 implementation task.

## Parallel Example: User Story 1

```text
Tests:          T015 tests/unit/test_colour.py   |  T016 tests/unit/test_blend.py
Implementation: T017 src/jwstcomp/colour.py      |  T018 src/jwstcomp/stretch.py  |  T019 src/jwstcomp/blend.py
Then:           T020 config.py → T021 compose.py → T022 integration test → T023, T024 validation
```

## Implementation Strategy

### MVP first

1. Phases 1–2: package, filter table, alignment to float layers.
2. Phase 3 (US1): colour model and compositor; validate on NGC628. **Stop and review the
   before/after image**: this is the core fix the user asked for.

### Incremental delivery

3. US2: linear composites as sources; the existing NGC628 configs render end to end.
4. US3: one CLI, incremental runs, validation.
5. US4 + Polish: move legacy code, rewrite the README, clean up.

Commit after each task or logical group; each phase ends in a working state.
