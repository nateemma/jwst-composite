# Feature Specification: Fixed LRGB Pipeline with Same-Filter Merging

**Feature Branch**: `main` (solo repository; work is committed directly to main)

**Created**: 2026-12-08

**Status**: Draft (revised 2026-12-08 after the owner chose a fixed flow)

**Input**: User description: "LRGB colour compositing and same-filter tile merging … combine
tiles of the same filter into one layer per filter … a before/after render of CassiopeiaA (and at
least Cartwheel and NGC628) is required." Revised by the owner on 2026-12-08: "Do we even need
the yaml files any more? They were mostly a way to get around 'bad' files and to allow tweaking
the contribution of each file. It makes more sense to me to have a consistent approach: combine
NIRCam files to create the background; combine same-filter files; overlay filter files onto
background." Decisions: fixed flow, per-file layer configs retired, plain NIRCam background (no
masked source overlay).

## Background

The current colour composite adds every file through its segmentation mask, which keeps compact
sources only: diffuse nebulosity is lost, highlights sum to white where many filters overlap, and
overlapping tiles of one filter are counted twice (CassiopeiaA has 43 MIRI files for 9 filters,
NGC7320 33 for 5). Each target also carries four or more hand-maintained YAML layer configs that
list files one by one, with blend modes and masks; they exist mainly to skip bad files and tweak
contributions.

A luminance-plus-colour ("LRGB") prototype for CassiopeiaA kept the full background and coloured
the diffuse emission without blowing out highlights. The owner accepted the approach and asked
for one consistent flow in place of per-file configs.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One consistent colour image per target (Priority: P1)

The owner runs the pipeline on a target and, with no configuration, gets a background image (the
NIRCam filters combined) and a colour composite whose brightness and structure are the
background's, with colour from all filters laid over it: strong where the colour data has
signal, fading to the background's own colour where it does not.

**Why this priority**: this is the problem the owner raised, and the main output of the project.

**Independent Test**: run the pipeline on CassiopeiaA with no settings file; compare the
composite with the background image and with the previous masked composite.

**Acceptance Scenarios**:

1. **Given** a target with NIRCam and MIRI data and no settings file, **When** the pipeline runs,
   **Then** it writes a background image and a colour composite, and the composite's brightness
   at every pixel equals the background's (within rounding).
2. **Given** an area where only one filter has strong signal, **When** rendered, **Then** that
   area takes that filter's palette colour.
3. **Given** an area where the colour data has no signal above noise, **When** rendered, **Then**
   the area shows the background's own colour, with no colour cast from noise.
4. **Given** an area where many filters are bright, **When** rendered, **Then** it is not pushed
   to white; its colour is the mix of those filters' colours weighted by their signal.
5. **Given** a target with no NIRCam data, **When** the pipeline runs, **Then** the background is
   made from all its filters and the composite is that same combination in colour.
6. **Given** the same inputs and settings, **When** run twice, **Then** the outputs are identical,
   and the second run reports everything up to date.

---

### User Story 2 - Tiles of one filter form one seamless layer (Priority: P1)

All files of the same filter (for any instrument) are combined into one layer for that filter
before anything else uses them. Where files overlap, the combined value is a weighted average,
not a sum.

**Why this priority**: the flow in US1 is defined per filter; without merging, overlaps are
double-counted and show as bands and wrong hues.

**Independent Test**: combine CassiopeiaA's seven F770W files and inspect the overlaps.

**Acceptance Scenarios**:

1. **Given** two overlapping files of one filter recording the same sky brightness, **When**
   combined, **Then** the overlap has that brightness (not double).
2. **Given** overlapping files of different exposure depth, **When** combined, **Then** the
   deeper file carries more weight in the overlap.
3. **Given** files of different filters, **When** combined, **Then** they are never merged with
   each other.
4. **Given** a filter with a single file, **When** combined, **Then** the layer equals that file.

---

### User Story 3 - Fix bad files and tune a target without file lists (Priority: P2)

The owner can, per target and optionally, exclude bad files (or whole filters), weight a
filter's contribution up or down, and adjust colour strength, stretch, crop and palette, in one
small settings file. Targets with no settings file use the defaults.

**Why this priority**: these were the real uses of the old layer configs; without them a bad
file would spoil a target.

**Independent Test**: add a settings file excluding one file and down-weighting one filter;
re-run; the excluded file no longer contributes and only the affected outputs are rebuilt.

**Acceptance Scenarios**:

1. **Given** a settings file that excludes a file, **When** the pipeline runs, **Then** that file
   contributes to no layer or image.
2. **Given** a settings file that sets a filter's weight to 0.5, **When** rendered, **Then** that
   filter's contribution to both background and colour is halved.
3. **Given** a settings file with an unknown key, file or filter name, **When** the pipeline
   starts, **Then** it reports the error before any slow step runs and changes nothing.
4. **Given** a change to the settings file, **When** the pipeline runs again, **Then** the
   affected outputs are rebuilt and alignment is not.
5. **Given** a target that still has old layer config files, **When** the pipeline runs, **Then**
   it warns once that they are no longer used, never deletes or edits them, and runs the fixed
   flow.

---

### Edge Cases

- The background covers less sky than the colour data (MIRI tiles outside the NIRCam field): the
  frame/crop rule decides the output area (default: the NIRCam data). Outside the background's
  coverage the composite is black.
- The colour data covers less sky than the background: those areas show the background's colour.
- A filter whose only file is excluded disappears from the palette (the remaining filters are
  re-spread over hue).
- Excluding every NIRCam file makes the target behave as one with no NIRCam data.
- A file has no exposure-time information: it is weighted equally in overlaps.
- MIRI coronagraph windows and tile-edge artefacts removed by the 2026-12-08 fix stay removed.
- Filter weight 0 removes the filter from both images but keeps its place in the palette.

## Requirements *(mandatory)*

### Functional Requirements

**Fixed flow**

- **FR-001**: The pipeline MUST, for every target, produce (a) one merged layer per filter,
  (b) a background image from the merged NIRCam filters (all filters if the target has no
  NIRCam data), and (c) a colour composite, without any per-target configuration.
- **FR-002**: The background MUST be the additive combination of its filters, each in its
  palette colour and scaled by its filter weight, with no segmentation masks.
- **FR-003**: The colour composite MUST take its brightness only from the background and its
  colour (chromaticity) from the additive combination of all merged filters in their palette
  colours, without masks; the colour data's brightness MUST NOT change the composite's
  brightness.
- **FR-004**: Colour strength at each pixel MUST increase monotonically with the colour data's
  signal, from none (background's own colour) at noise level to full where the signal is strong.
- **FR-005**: Where colour strength is partial, the result MUST lie between the background's own
  colour and the colour data's chromaticity at the same brightness, without adding brightness or
  producing a hue outside that range.
- **FR-006**: Highlights MUST NOT be driven to white by the number of overlapping filters.
- **FR-007**: All combination MUST happen on linear data, with exactly one display stretch per
  output image; the composite's stretched brightness MUST equal the background image's when
  both use the same stretch settings.

**Merging**

- **FR-008**: Files of the same filter (same instrument and filter name), after alignment to the
  common grid, MUST be merged into one layer per filter before use.
- **FR-009**: In overlaps the merged value MUST be a weighted average, weighted by each file's
  exposure depth where known (equally otherwise), with a gradual falloff of weight towards each
  file's edge so that small background differences do not show as seams. Before averaging,
  each file's background level MUST be matched to the files it overlaps (a constant shift, the
  lowest-background file keeping its level), because files from different programmes can sit on
  very different pedestals. Where one file alone has data, the merged value MUST equal that file
  after this shift.
- **FR-010**: All files of a filter MUST share one brightness scaling, so merging introduces no
  steps at file boundaries.
- **FR-011**: Merged layers MUST be stored and reused, and rebuilt only when an input file, the
  exclusions or the merge rule change.

**Settings**

- **FR-012**: Each target MAY have one optional settings file supporting: excluded files and
  filters; per-filter weights (0–5); colour strength; colour-signal range; stretch; crop; palette.
- **FR-013**: The settings file MUST be validated before any slow step; unknown keys, unknown
  file or filter names and out-of-range values MUST be reported together, and nothing changed.
- **FR-014**: Changing the settings file MUST rebuild only the outputs it affects (merged layers
  only if exclusions change; images otherwise), never the alignment.
- **FR-015**: The pipeline MUST NOT create, modify or delete settings files or old layer configs.

**Retirement of per-file configs and masks**

- **FR-016**: Per-file layer configs (`config*.yaml`), their generation step, blend modes,
  gating and segmentation masks MUST be removed from the pipeline. If old config files are
  present, a single warning per target MUST say they are ignored.
- **FR-017**: The command line MUST drop options that only applied to layer configs and report
  a clear error if they are used.
- **FR-018**: README and contracts MUST describe the new flow and the settings file.

**Validation**

- **FR-019**: Before/after renders of CassiopeiaA, Cartwheel and NGC628 (previous masked composite
  vs new composite) MUST be produced and accepted by the owner before the remaining targets are
  re-run.

### Key Entities

- **Merged filter layer**: one per filter; the weighted average of that filter's files on the
  common grid.
- **Background**: linear image combining the merged NIRCam filters (or all filters).
- **Colour image**: linear image combining all merged filters; supplies chromaticity only.
- **Colour strength map**: per-pixel 0–1 weight from the colour image's signal.
- **Target settings**: the optional per-target file of exclusions, weights and tuning values.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For CassiopeiaA, the composite's brightness matches the background's to within 2 %
  of full scale for at least 99 % of pixels inside the background's coverage.
- **SC-002**: For CassiopeiaA, the share of dark pixels (below 5 % of full brightness) inside the
  background's coverage is no more than the background image's plus 1 percentage point, against
  roughly half the image in the previous masked composite.
- **SC-003**: For CassiopeiaA, the share of pixels clipped to white in the composite is no more
  than in the background image.
- **SC-004**: In CassiopeiaA's merged F770W layer, the median brightness in the one-pixel band
  just inside the file overlaps differs from the one-pixel band just outside them by less than
  5 % (no seam, no double counting). (A wider comparison measures the nebula, not the merge:
  the small tiles were pointed at the brightest parts of the remnant.)
- **SC-005**: A target with no settings file runs end to end with no configuration written or
  needed; a second run reports every step up to date.
- **SC-006**: The owner accepts the before/after renders of CassiopeiaA, Cartwheel and NGC628.
- **SC-007**: Rendering a target's background plus composite takes no longer than rendering its
  previous `nircam` + `background` + `composite` configs on the same machine.
- **SC-008**: The automated test suite runs in under 1 minute and passes.
- **SC-009**: The pipeline's own code shrinks: the layer-config, blend-mode and mask code paths
  are gone.

## Assumptions

- Exposure depth for merge weighting is the file's effective exposure time from its header.
- The palette rules of feature 001 (wavelength rank default, `table` option) are unchanged and
  apply to the filters that remain after exclusions.
- Default stretch settings are those of feature 001; the background and composite share them.
- The defaults (colour-signal range, edge falloff) are tuned on CassiopeiaA and checked on
  Cartwheel and NGC628; per-target tuning uses the settings file.
- Old layer configs and their outputs on disk are left for the owner to delete.
- All targets need re-aligning anyway (2026-12-08 mask fix); removing segmentation masks from
  alignment adds no extra cost.
- Re-running the remaining targets is out of scope until SC-006 is met.
- Commits go directly to main; pushing only when the owner asks.
