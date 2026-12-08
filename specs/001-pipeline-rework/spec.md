# Feature Specification: Pipeline Rework — Colour Fidelity and Architecture Cleanup

**Feature Branch**: `001-pipeline-rework`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "Rework the JWST composite pipeline to fix the colour problems identified in the code review and clean up the architecture, in line with the constitution. P1: colour fidelity — final composites must show each filter in its table colour (blue for short NIRCam wavelengths through to orange/red for long MIRI wavelengths) instead of the current muddy brown; causes are MIRI and unlisted NIRCam filters using the afmhot colormap instead of the filter table, colour ramps that darken hue into brown, RGB interpolation/hue averaging of complementary colours, and segmentation masks built from normalised source label IDs that dim sources at random. P2: correct data handling — linear float intermediates instead of 8-bit PNGs between steps, single final stretch, binary segmentation masks, fix scale_data divide bug and load_image_file undefined variable. P3: architecture — an importable package with no import-time side effects, a single filter table, one CLI that runs any subset of steps on a target directory, skips up-to-date steps, never overwrites hand-edited configs, validated configs, logging, pytest tests for the image maths, experiments moved out of the main tree, README updated. Existing per-target YAML layer configs should keep working or be migrated automatically."

## Clarifications

### Session 2026-12-07

- Q: Which way should filters get their colours? (NGC628 rendered with the table, a fixed
  JWST-wide scale, rank within the target, and rank within each instrument) → A: rank within the
  target: shortest filter present is blue, longest red, evenly by rank. Constitution amended to
  v1.1.0. The table remains available as `palette: table`.
- Q: NGC628's mosaic is mostly empty (one MIRI product spans 97% of it, NIRCam 22%). Crop
  outputs? → A: crop to the NIRCam area by default, with a per-config option to turn it off.

## User Scenarios & Testing *(mandatory)*

The user is an amateur astro-imager who downloads JWST Level-3 products for a target (a
directory of FITS files per target) and runs the pipeline to produce colour composite images.
They tune the look of each target by editing that target's layer config.

### User Story 1 - Composites show true filter colours (Priority: P1)

The user runs the pipeline on a target that has both NIRCam and MIRI data. The final composite
shows short-wavelength structure in blues, mid wavelengths in cyans/greens/yellows and the
longest MIRI wavelengths in oranges and reds, each matching that filter's colour in the
target's palette (by default the target's filters spread by wavelength rank from blue to red;
see Clarifications). Regions where filters overlap mix their colours additively (for example blue plus orange
reads as a brighter, whiter tone), never as muddy brown or grey.

**Why this priority**: Colour that encodes wavelength is the whole point of the project, and
the brown overlays are the defect the user reported.

**Independent Test**: Run the pipeline on one reference target (NGC628) and on synthetic test
images; compare the hue of each filter's contribution in the output to its palette colour.

**Acceptance Scenarios**:

1. **Given** a target containing a MIRI F1130W image, **When** the composite is produced,
   **Then** pixels dominated by F1130W have the hue of F1130W's palette colour (not an
   orange-brown taken from any other colour scheme).
2. **Given** a NIRCam filter that was missing from the old NIRCam list (for example F335M),
   **When** the composite is produced, **Then** it is coloured from the palette like any
   other filter.
3. **Given** a faint region of a single filter, **When** the composite is produced, **Then**
   the region is dim but keeps the filter's hue and saturation rather than shifting toward brown.
4. **Given** a segmentation map with many sources, **When** it is used as a mask, **Then** every
   detected source is shown at the same strength, regardless of its label number.
5. **Given** a blue layer composited over an orange layer at partial opacity, **When** they are
   combined, **Then** the result is not darker or less saturated than both inputs.

---

### User Story 2 - Faithful data handling between steps (Priority: P2)

The user runs the pipeline end to end. Image data keeps its full precision and dynamic range from
the FITS read to the final image: intermediate results are not quantised to 8 bits, brightness is
stretched once at the end, and known numerical bugs no longer distort the data.

**Why this priority**: Repeated quantisation and per-layer renormalisation lose faint detail and
make the result depend on processing order; fixing this is needed for the colour work to hold.

**Independent Test**: Run on synthetic data with known values and on one reference target; check
that intermediates preserve values beyond 256 levels and that layer order does not change the
output of an order-independent composition.

**Acceptance Scenarios**:

1. **Given** an input with faint structure spanning far more than 256 brightness levels,
   **When** it passes through alignment to composition, **Then** the intermediate retains those
   distinct levels.
2. **Given** the same set of layers in two different orders using an order-independent
   combination, **When** both are composed, **Then** the outputs are identical.
3. **Given** per-filter clipping limits, **When** data is scaled, **Then** the minimum maps to 0
   and the maximum maps to 1.
4. **Given** an image loaded with normalisation requested, **When** it is loaded, **Then** it
   loads without error.

---

### User Story 3 - One reliable command to run the pipeline (Priority: P3)

The user runs a single command against a target directory, optionally choosing which steps to run.
Steps whose outputs are already up to date are skipped, so re-running after editing a layer
config only redoes the composition, not the slow alignment. Their hand-edited layer configs are
never overwritten. A mistake in a config (unknown blend mode, missing file, typo in a key) is
reported clearly before any slow work starts. Their existing per-target configs keep working.

**Why this priority**: This is where day-to-day time is lost; it builds on the corrected colour
and data handling.

**Independent Test**: On a reference target, run the full pipeline, edit a config, re-run, and
confirm only composition repeats and the edited config is unchanged; run with an invalid config
and confirm a fast, specific error.

**Acceptance Scenarios**:

1. **Given** a target already fully processed, **When** the user re-runs the pipeline with no
   changes, **Then** every step reports it is up to date and no images are recomputed.
2. **Given** an edited layer config, **When** the user re-runs, **Then** only the composition
   steps that depend on that config run.
3. **Given** a target with existing hand-edited configs, **When** config generation runs,
   **Then** the existing configs are left unchanged and the user is told how to force
   regeneration.
4. **Given** a config with an unknown blend mode, **When** the pipeline starts, **Then** it stops
   within seconds naming the layer, the bad value and the valid choices.
5. **Given** an existing config from before this change (referencing `_img.png` files and old
   blend mode names), **When** the pipeline runs, **Then** it is accepted, with a warning for any
   option whose behaviour has changed.
6. **Given** the user asks to run only some steps, **When** the command runs, **Then** only those
   steps (and none of the others) execute.

---

### User Story 4 - Maintainable, tested codebase (Priority: P4)

A developer (the user, or an agent working for them) can change one part of the pipeline without
fear of breaking another: the code is an importable library with one filter table, automated
tests cover the image maths, experiments are kept separate, and the README matches how the
pipeline actually works.

**Why this priority**: Long-term health; delivers value only after the user-facing stories.

**Independent Test**: Run the automated test suite; import every module without side effects;
follow the README from a fresh clone to a produced image.

**Acceptance Scenarios**:

1. **Given** a fresh environment, **When** any pipeline module is imported, **Then** nothing is
   executed, read or written.
2. **Given** the repository, **When** the test suite runs, **Then** it passes and covers filter
   lookup, colour mapping, stretching, masking and every blend mode.
3. **Given** a new reader, **When** they follow the README, **Then** the commands, steps,
   outputs and config format described match the actual behaviour.

---

### Edge Cases

- A filter that is not in the filter table: processed with a clearly logged warning and a
  documented neutral fallback colour, never silently re-routed to another colour scheme.
- A target with only NIRCam or only MIRI data: the pipeline still produces a composite; steps
  that need the missing instrument are skipped with a message.
- A filter image without a matching segmentation map: layers that request masking are used
  unmasked, with a warning.
- Saturated star cores (holes inside the image footprint): handled as bright, not as gaps.
- Areas outside every image footprint: transparent/black, never coloured.
- Old 8-bit PNG intermediates exist but the new float intermediates do not: alignment runs once
  to create them; old files are left in place.
- Very large mosaics: memory use stays bounded to roughly a few full-resolution layers at a time.
- Multiple images of the same filter (different observations): each is a separate layer with
  the same colour.
- Interrupted run: the next run redoes only the incomplete step; partial outputs are never
  treated as up to date.

## Requirements *(mandatory)*

### Functional Requirements

**Colour fidelity (P1)**

- **FR-001**: Every filter MUST be coloured from the config's palette, for NIRCam and MIRI
  alike. The default palette (`rank`) orders the target's filters by pivot wavelength and spreads
  them evenly over hue from blue to red; `palette: table` uses the filter table's colours. Both
  derive only from the filter table (Constitution v1.1.0, Principles I and III).
- **FR-027**: Output images MUST by default be cropped to the area covered by NIRCam data (the
  background), with a per-config `crop` choice of `nircam`, `data` (all exposures) or `none`
  (whole mosaic). Configs with different crops MUST still combine correctly.
- **FR-002**: Colouring a filter MUST scale its colour by intensity only, so the hue and
  saturation of a filter's contribution are constant across brightness levels.
- **FR-003**: Combining layers MUST NOT linearly average hue values or interpolate complementary
  colours in a way that lowers both brightness and saturation below the inputs.
- **FR-004**: The final brightness stretch MUST change brightness while preserving each pixel's
  colour ratios.
- **FR-005**: Segmentation masks MUST be binary (source present / not present), optionally with
  softened edges, independent of source label numbers.
- **FR-006**: Highlight handling MUST NOT clip individual colour channels in a way that shifts
  hue (for example, capping each channel at 0.9 separately).

**Data handling (P2)**

- **FR-007**: Intermediate results passed between steps MUST be stored at full floating-point
  precision; 8-bit images MUST only be produced as final outputs or previews.
- **FR-008**: The display stretch MUST be applied once, at the end of composition; composition
  MUST NOT renormalise after every layer.
- **FR-009**: Scaling between clip limits MUST map the lower limit to 0 and the upper limit to 1.
- **FR-010**: Loading an image with normalisation requested MUST work (fixes the current
  undefined-variable failure).
- **FR-011**: Aligned intermediates for all filters of a target MUST share one pixel grid.

**Pipeline operation (P3)**

- **FR-012**: A single command MUST run the pipeline on a target directory, with the ability to
  choose any subset of steps; steps always run in dependency order.
- **FR-013**: Each step MUST skip itself when its outputs are newer than all of its inputs
  (data files and config), unless the user forces it.
- **FR-014**: Generated configs MUST NOT overwrite existing config files unless the user passes
  an explicit force option.
- **FR-015**: Configs MUST be validated before any processing: unknown keys, unknown blend
  modes, out-of-range opacities and missing files are reported with layer, value and valid
  options.
- **FR-016**: Existing per-target configs MUST keep working: references to old `_img.png`
  intermediates resolve to the new intermediates, and old blend mode names are accepted, mapped
  to colour-preserving behaviour where the old behaviour caused hue drift, with a warning.
- **FR-017**: Raw downloaded data MUST never be modified or deleted.
- **FR-018**: Progress and diagnostics MUST go through a logging facility with selectable
  verbosity.
- **FR-019**: The pipeline MUST support running across all target directories in one command
  (replacing the existing batch scripts).
- **FR-020**: A reduced-resolution preview mode MUST be available for fast iteration on configs.

**Maintainability (P4)**

- **FR-021**: All filter metadata MUST live in one table; filter and instrument are read from
  the FITS header, falling back to the file name.
- **FR-022**: Importing any module MUST have no side effects.
- **FR-023**: Automated tests MUST cover filter lookup, colour mapping, stretches, masks and
  every blend mode, including the colour-preservation properties in FR-002 to FR-005.
- **FR-024**: Experimental and superseded scripts MUST be moved out of the main code path into
  a separate experiments area.
- **FR-025**: The README MUST describe the new command, steps, outputs, config format and
  migration from the old scripts.
- **FR-026**: Every declared dependency MUST be used, and every used dependency declared.

### Key Entities

- **Target**: A directory of downloaded data for one astronomical object; holds raw FITS files,
  intermediates, configs and outputs.
- **Filter**: A JWST filter: name, instrument, wavelength range, display colour.
- **Exposure**: One calibrated image for one filter (data, sky coordinates, optional
  segmentation map).
- **Aligned Layer**: An exposure resampled onto the target's shared pixel grid, at full
  precision, with its binary mask.
- **Layer Config**: The user-editable recipe for a composite: output name, ordered layers, and
  for each layer its source, colouring, masking, opacity and blend mode.
- **Composite**: A final image produced from a layer config.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every filter, an isolated layer of that filter composited on black has a hue
  within 5° of its palette colour at all brightness levels above the noise floor.
- **SC-002**: In the NGC628 reference composite, the share of image pixels classified as brown
  (low-to-mid brightness, orange hue, low saturation) drops by at least 75% compared with the
  baseline output, judged alongside a side-by-side before/after render.
- **SC-003**: Every detected source in a segmentation map is shown at the same mask strength
  (100% of sources, regardless of label number).
- **SC-004**: Re-running the pipeline on an unchanged, fully processed target completes in under
  10 seconds and recomputes nothing.
- **SC-005**: After editing only a layer config, a re-run redoes composition only; alignment is
  never repeated.
- **SC-006**: A config error is reported within 5 seconds of starting, before any slow step.
- **SC-007**: 100% of the existing per-target configs in the repository load and render without
  manual edits.
- **SC-008**: The automated test suite runs in under 1 minute and passes.
- **SC-009**: A new reader can produce a composite for a target by following only the README.

## Assumptions

- The user runs the pipeline locally on macOS with enough disk space for float intermediates
  (roughly 4× the size of the current 8-bit PNG intermediates).
- Re-running alignment once per target to produce the new full-precision intermediates is
  acceptable; it is slow but one-off.
- The final output format stays an 8-bit PNG per composite; higher bit-depth output is out of
  scope.
- Old intermediates and outputs are left on disk; cleanup is the user's choice.
- Palette: originally the table colours were assumed to be the intended palette. Validation on
  NGC628 showed they cluster the common NIRCam filters between cyan and yellow (a yellow-green
  galaxy), so the owner chose a wavelength-rank palette (see Clarifications).
- Calibration of raw data with the STScI pipeline and downloading from MAST remain out of scope.
- Old blend mode names that produced hue drift (`hue_mix`, `color_mix`, `color_ave`, `color`)
  are mapped to colour-preserving equivalents rather than reproduced exactly; the visual result
  of those configs will change, intentionally.
- The layered Photoshop export scripts are treated as experiments, not part of the pipeline.
