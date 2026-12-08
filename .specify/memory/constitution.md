# JWST Composite Constitution

## Core Principles

### I. Colour Fidelity

The colour of each filter in the final image MUST be a deterministic function of the filter and
of the set of filters present in the target, MUST preserve wavelength order, and MUST survive
composition without hue drift.

- Default palette (wavelength rank): the filters of a palette are ordered by pivot wavelength
  and spread evenly over its hue span at a fixed saturation. The background palette spans blue
  (shortest) to red (longest) and holds the background filters (NIRCam, or all filters if there
  is no NIRCam). The overlay palette holds the remaining (MIRI) filters over the warm end of the
  scale (yellow → red), so mid-infrared emission always reads as warm on top of the background.
  A filter not present is placed by log-wavelength interpolation between its neighbours; a
  palette with a single filter uses white (full span) or the middle of its span.
- The filter table's hand-made colours remain available as an explicit per-config choice
  (`palette: table`); no other source of filter colours is permitted.
- Wavelength order MUST be preserved within each palette: a shorter-wavelength filter is never
  assigned a redder hue than a longer-wavelength filter of the same palette. Across the two
  palettes the order is by role (background, then warm overlay), not by hue.
- A white balance (one constant factor per channel, the same for every pixel) and a chroma gain
  (channels moved away from their mean at constant mean and hue, fading to none in the
  highlights) MAY be applied to a combined image before stretching. The chroma gain MUST be
  limited per pixel so that no channel is clipped.
- Each filter contributes `intensity × filter colour`; contributions are combined additively
  (or in a perceptual space such as Oklab with circular hue handling), never by averaging hue
  as a linear number or by interpolating complementary colours in RGB.
- Brightness stretches MUST scale R, G and B by the same factor (Lupton-style), driven by the
  pixel's intensity (channel mean or brightest channel), so stretching changes brightness but
  not hue or saturation.
- Colour maps MUST NOT encode hue changes into the dark end of the ramp (dimmed orange reads as
  brown); faint signal is dim, not a different colour.
- If masks are used, they gate where a layer appears and MUST NOT carry arbitrary per-source
  intensity (segmentation maps become binary, label > 0). The default flow uses no masks.
- Luminance–colour (LRGB) composition is permitted: brightness may come from one composite (the
  luminance source) and colour from an additive combination (here: the luminance source plus
  overlay emission). The colour is applied as chromaticity only (RGB divided by its luminance),
  so it never adds brightness. Overlay filters contribute only their signal above their own sky
  level, faded in by a monotonic function of that signal.

Rationale: the purpose of the project is that colour encodes wavelength. Muddy or brown output
means that information has been destroyed. Spreading the target's own filters over the full hue
range (chosen 2026-12-07 after comparing NGC628 renders) keeps wavelength order while giving the
most contrast; the hand-made table clustered the common NIRCam filters between cyan and yellow. LRGB
(adopted 2026-12-08 after CassiopeiaA renders) keeps diffuse emission that segmentation masks drop
and stops highlights summing to white where many filters overlap. The white-balanced background
and warm MIRI overlay (adopted 2026-12-08 after NGC7320, CassiopeiaA and NGC628 renders) recover
the colour detail that an unbalanced rank palette averaged away into a cyan cast.

### II. Linear Float Data Path

Image data MUST stay as linear float32 from FITS read to final composition.

- Exactly one display stretch is applied, at the end of composition.
  In LRGB composition the luminance is read from the luminance source's linear composite, not
  from its display image; per-pixel colour-strength weights may use a stretched copy of the
  colour data, but such weights never reach the output as brightness.
- 8-bit PNG (or other quantised formats) is used only for final outputs and optional previews,
  never as the hand-off format between pipeline steps. Intermediates are float32 FITS or `.npy`.
- Composition MUST NOT renormalise after every layer; layer order may affect blending only where
  the chosen blend mode is intentionally order-dependent.

Rationale: repeated quantisation and renormalisation lose dynamic range and make results depend
on processing order rather than on the data.

### III. Single Source of Filter Truth

All filter metadata (name, instrument, wavelength range, table colour) MUST live in one table.

- Filter and instrument are read from the FITS header, with the file name as fallback only.
- No secondary lists may duplicate or contradict the table. Derived palettes (Principle I) are
  computed only from the table's wavelengths and the filters present; they MUST NOT carry their
  own per-filter list.
- An unknown filter MUST produce a clear warning and a visible, documented fallback; it MUST NOT
  silently route to a different colour scheme.

Rationale: the brown-overlay defect came from a filter list and a colour table that disagreed.

### IV. Modular Library, Thin CLI

Processing logic lives in an importable package; scripts are thin.

- Importing any module MUST have no side effects: no reading `sys.argv`, no calling `main()`,
  no file I/O at import time.
- No mutable module-level global state; configuration is passed explicitly.
- No circular imports between modules; dependencies flow one way
  (filters/io → stretch/colour/merge/lrgb → compose → pipeline → CLI).
- A single command-line entry point runs any subset of pipeline steps on a target directory.
- Dead code and commented-out alternatives are removed, not kept inline; history lives in git.

Rationale: the baseline's tangled utility modules make every change risky and hard to test.

### V. Reproducible and Non-Destructive

- Raw downloaded data MUST never be modified or deleted by the pipeline.
- User-edited files (per-target settings) MUST never be overwritten or deleted by the pipeline.
- Given the same inputs and config, the pipeline MUST produce the same output.
- Each step MUST skip itself when its outputs are newer than its inputs, unless forced.
- Settings are validated on load: unknown keys, files or filters fail fast with a clear
  message before any slow work starts.

Rationale: reprojection is slow and hand-tuned settings are valuable; neither should be lost or
recomputed by accident.

### VI. Tested Image Maths

- Pure functions (filter parsing, colour mapping, stretches, merging, LRGB combination) MUST have
  automated `pytest` tests using small synthetic arrays.
- Colour behaviour MUST be covered by property tests, for example: a filter colour composited
  onto black keeps its hue; a stretch preserves RGB ratios; LRGB keeps the luminance source's
  brightness.
- Any change to colour, stretch, merging or combination behaviour MUST include a before/after render of
  at least one reference target, attached to the commit or pull request.
- Ad hoc experiment scripts live under `experiments/` and are not mistaken for tests.

Rationale: visual output is easy to break silently; cheap numeric tests catch regressions before
a multi-gigabyte run does.

## Technical Constraints

- Language: Python 3, with dependencies declared in `pyproject.toml`. Core stack: numpy, scipy,
  astropy, reproject, scikit-image, pillow, pyyaml. Every declared dependency MUST be used;
  unused imports (e.g. `xgboost`) are removed.
- Data: FITS inputs and generated images are never committed to git. The repository holds code,
  docs, specs and optional per-target settings files only.
- Scale: targets can exceed 20 GB and mosaics can be very large. Steps MUST process one layer at
  a time rather than holding every full-resolution layer in memory, and SHOULD offer a reduced-
  resolution preview mode for fast iteration.
- Output: logging uses the `logging` module, not `print`, so verbosity can be controlled.

## Development Workflow

- Features follow the Spec Kit flow: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` →
  `/speckit-implement`, with `/speckit-clarify` and `/speckit-analyze` as needed.
- The plan's Constitution Check MUST list any principle a change cannot yet satisfy, with the
  reason and the follow-up feature that will close the gap. Incremental migration of the baseline
  code is expected; new code MUST comply.
- Changes are small, focused commits. `README.md` is updated in the same change whenever the
  pipeline steps, commands, config format or dependencies change.
- Tests (Principle VI) MUST pass before a change is merged to `main`.

## Governance

This constitution takes precedence over other project conventions. Amendments are made through
`/speckit-constitution`, recorded in git, and described in the commit message.

Versioning follows semantic versioning:

- MAJOR: a principle is removed or redefined in a backward-incompatible way.
- MINOR: a principle or section is added or materially expanded.
- PATCH: clarifications and wording fixes.

Every plan and review checks compliance with the Core Principles. Any deviation MUST be
justified in the plan's Complexity Tracking table; unjustified complexity is rejected.

**Version**: 2.0.0 | **Ratified**: 2026-12-07 | **Last Amended**: 2026-12-08
