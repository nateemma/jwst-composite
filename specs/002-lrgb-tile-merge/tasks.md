# Tasks: Fixed LRGB Pipeline with Same-Filter Merging

**Input**: `specs/002-lrgb-tile-merge/` (spec, plan, research, data-model, contracts, quickstart)

**Tests**: required (Constitution VI).

**Organization**: US1 and US2 are both P1 and US1 depends on US2's merged layers, so US2 comes
first. US3 (settings) builds on the settings loader from Phase 2.

## Phase 1: Setup

- [X] T001 Preserve "before" images: copy `composite.png` to `composite_masked.png` in CassiopeiaA/, Cartwheel/ and NGC628/ (FR-019); record the baseline test count/duration in specs/002-lrgb-tile-merge/validation.md

---

## Phase 2: Foundational (blocking)

- [X] T002 Create src/jwstcomp/settings.py: `Settings` dataclass with data-model.md `Settings.exclude`, `Settings.filter_weight`, `Settings.colour_strength`, `Settings.colour_signal`, `Settings.stretch.soft`, `Settings.stretch.white_percentile`, `Settings.stretch.black_percentile`, `Settings.crop`, `Settings.palette`, `Settings.path`; `SettingsError(errors)`; `load(target, exposures) -> Settings` validating every key, name and range per contracts/settings.md and collecting all errors; `legacy_configs(target)` listing ignored `config*.yaml`
- [X] T003 In src/jwstcomp/settings.py add `FilterGroup` (data-model.md `FilterGroup.filter`, `FilterGroup.stems`, `FilterGroup.weight`) and `filter_groups(exposures, settings) -> list[FilterGroup]` (exclusions applied, sorted by pivot wavelength) and `palette(groups, settings)`
- [X] T004 [P] Unit tests in tests/unit/test_settings.py: defaults with no file; every key parsed; unknown key / stem / filter / weight for absent filter / out-of-range values all reported together; case-insensitive names; `_i2d.fits` suffix accepted; exclusions by stem and by filter; groups sorted by wavelength; a weight-0 filter keeps its palette position; legacy config detection
- [X] T005 Remove the segmentation mask from alignment and the layer format: drop segm reprojection, `masks` import and `RIM_*` fingerprint terms in src/jwstcomp/align.py; drop `AlignedLayer.mask`, `full_mask`, MASK HDU read/write and bump `FORMAT_VERSION` to 4 in src/jwstcomp/layers.py (data-model.md "AlignedLayer (changed)"); add an `extra` header-cards parameter to `write_layer`; update tests/unit/test_layers.py, tests/unit/test_cutouts.py, tests/unit/test_precision.py and tests/unit/test_fields.py accordingly (drop_edge_rims/drop_segments_outside tests go with masks.py)

**Checkpoint**: settings load; alignment produces mask-free layers.

---

## Phase 3: User Story 2 — Tiles of one filter form one seamless layer (P1)

**Goal**: one merged layer per filter, weighted average in overlaps, cached.

**Independent Test**: merge CassiopeiaA F770W; overlap vs single-file medians within 5 % (SC-004).

- [X] T006 [P] [US2] Property tests in tests/unit/test_merge.py: equal overlapping tiles → merged equals tile (no doubling); single tile unchanged; higher EFFEXPTM dominates overlap; single-coverage pixels equal their tile; taper is 1 inside, ≥ floor at the edge, monotonic; different clip ranges raise; `MERGEIN` changes with the stem set; up-to-date logic (version, inputs, mtimes)
- [X] T007 [US2] Create src/jwstcomp/merge.py: `MERGE_VERSION`, `TAPER_PIXELS = 64`, `TAPER_FLOOR = 0.02`, `TAPER_REDUCE = 8`; `merged_path(target, filter_name, preview)`; `edge_taper(footprint, taper_px)`; `exposure_weight(i2d_path)`; `merge_layers(layers, weights) -> AlignedLayer` setting data-model.md `MergedLayer.stem`, `MergedLayer.filter`, `MergedLayer.data`, `MergedLayer.clip`, `MergedLayer.fingerprint` (research.md R4)
- [X] T008 [US2] In src/jwstcomp/merge.py add `inputs_hash(stems)`, `is_up_to_date(path, input_paths, stems)` and `build(target, group, exposures, preview)` reading tiles with `layers.read_layer(…, preview)` and writing data-model.md `MergedLayer.MERGEVER` and `MergedLayer.MERGEIN` via `layers.write_layer(…, extra=…)`; `merge_target(target, groups, exposures, preview, force, jobs) -> str` running out-of-date filters in parallel (`resources.auto_jobs`, ≈ 12 B × union-box pixels)

**Checkpoint**: `merge` step logic exists and is tested.

---

## Phase 4: User Story 1 — One consistent colour image per target (P1) 🎯

**Goal**: background + LRGB composite from merged layers with no configuration.

**Independent Test**: run CassiopeiaA with no settings; SC-001 – SC-003.

- [X] T009 [P] [US1] Property tests in tests/unit/test_lrgb.py: output channel mean equals background mean (any w, k); w = 0 → output equals background; single colour, w = 1 → output hue equals that colour; strength bound keeps hue, no negative channel, chroma ≤ 3; strength map monotonic, 0 below `lo`, 1 at/above `hi`, 0 outside colour footprint; deterministic
- [X] T010 [P] [US1] Create src/jwstcomp/lrgb.py (pure): `strength_map(lum_c, footprint, lo_pct, hi_pct)` (R3), `chroma_gain(planar_c, lum_c, strength)` (R2), `combine(background, colour, footprint_c, settings)` in place, strip-wise (R1)
- [X] T011 [US1] Rewrite src/jwstcomp/compose.py: `output_paths(target, preview)`; `frame_for(target, groups, crop, preview)` from aligned layer headers of the grouped stems; `_accumulate(groups, target, preview, frame, palette, which)` adding weight × merged layer × palette colour into planar float32; `render(target, settings, groups, preview)` → background (normalise, linear write, PNG) then colour accumulation, `lrgb.combine`, composite linear write with `RENDERFP` and PNG, one stretch per image (data-model.md "Outputs"); `render_fingerprint(...)` and `is_up_to_date(...)`
- [X] T012 [US1] Rewrite src/jwstcomp/pipeline.py: `STEPS = ("align", "merge", "compose")`; `Plan(target, exposures, settings, groups, warnings)`; `prepare()` loads settings (SettingsError → ConfigError-equivalent), warns once about legacy configs; `run()` executes align → merge → compose with skip/failed statuses; `check_status()` for all three; delete `config.py`, `blend.py`, `masks.py` from src/jwstcomp/
- [X] T013 [US1] Update src/jwstcomp/cli.py per contracts/cli.md: steps `align,merge,compose`, `configs` → error naming `jwstcomp.yaml`, remove `--config`, `check` validates settings, `filters TARGET` honours exclusions; error printing for settings errors
- [X] T014 [US1] Rewrite tests/integration/test_pipeline.py and tests/integration/test_synthetic_target.py for the fixed flow: full run writes background/composite and merged layers, second run all up-to-date; composite luminance equals background luminance (linear, ≤ 1e-4 relative); each lone filter keeps its palette hue in the composite; steps subset; preview outputs; interrupted render leaves no output; serial vs parallel identical; `--config` and `configs` rejected; legacy config warning; delete tests/unit/test_config.py, tests/unit/test_blend.py, tests/unit/test_masks.py, tests/integration/test_legacy_configs.py; update tests/unit/test_imports.py module list; extend tests/conftest.py so the synthetic target has two overlapping MIRI tiles of one filter

**Checkpoint**: MVP — `jwstcomp run TARGET` produces both images with no configuration.

---

## Phase 5: User Story 3 — Fix bad files and tune a target without file lists (P2)

**Goal**: settings change outputs and reruns only what they affect.

**Independent Test**: quickstart.md §3.

- [X] T015 [US3] Integration tests in tests/integration/test_pipeline.py: excluded file contributes nothing (merged layer equals the remaining tile); weight 0.5 halves that filter's background contribution; weight change reruns compose only; exclusion change reruns merge for that filter and compose, not align; invalid settings exit 2 before any work and change nothing; settings and legacy configs are never modified
- [X] T016 [US3] Make `RENDERFP` (src/jwstcomp/compose.py) cover every non-exclusion setting and `MERGEIN` (src/jwstcomp/merge.py) the exclusions, so T015 passes (FR-014)

---

## Phase 6: Polish & Validation

- [X] T017 [P] Update README.md: the fixed flow, steps, `jwstcomp.yaml` (link contracts/settings.md), outputs, retirement of `config*.yaml`; update specs/001-pipeline-rework/contracts/cli.md and layer-config.md with a "superseded by 002" note (FR-018)
- [X] T018 [P] Add experiments/lrgb_check.py implementing quickstart.md §4 (SC-001 – SC-004, SC-007)
- [X] T019 Run `.venv/bin/pytest -q` (SC-008, SC-009: confirm removed modules gone)
- [X] T020 Run CassiopeiaA (preview, then full) per quickstart.md §2; run experiments/lrgb_check.py; record in specs/002-lrgb-tile-merge/validation.md; tune `colour_signal` / `TAPER_PIXELS` defaults only if SC-001 – SC-004 fail
- [X] T021 Run Cartwheel and NGC628; build before/after images (composite_masked.png vs composite.png) for all three targets in the scratchpad; record in specs/002-lrgb-tile-merge/validation.md (FR-019); stop for the owner's acceptance (SC-006) before other targets
- [X] T022 Commit on main (no push without the owner's request)

---

## Dependencies & Execution Order

- T001 → T002 → T003 → T005 → {T006–T008} → {T009, T010} → T011 → T012 → T013 → T014 → T015–T016
  → T017–T022.
- [P] pairs: T004 with T005; T006 with T007 (test-first); T009 with T010; T017 with T018.
- T012 deletes `config.py`/`blend.py`/`masks.py` only once T011 no longer imports them; T014
  removes their tests in the same change so the suite stays green.

## Implementation Strategy

MVP = Phases 1–4 (fixed flow, defaults). Phase 5 adds settings behaviour checks. Phase 6
validates on real targets and stops for acceptance before the remaining targets are re-run.
