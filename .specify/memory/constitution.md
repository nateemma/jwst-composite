<!--
Sync Impact Report
==================
Version change: (unratified template) → 1.0.0
Modified principles: none (initial adoption)
Added principles:
  I.   Colour Fidelity
  II.  Linear Float Data Path
  III. Single Source of Filter Truth
  IV.  Modular Library, Thin CLI
  V.   Reproducible and Non-Destructive
  VI.  Tested Image Maths
Added sections: Technical Constraints; Development Workflow; Governance
Removed sections: none
Templates: plan-template.md "Constitution Check" reads this file at runtime; no template edits needed.
Deferred TODOs: none
Note: the current code (baseline commit 3e8f55d) predates this constitution and does not yet
comply with Principles I–VI; bringing it into compliance is the purpose of upcoming features.
-->

# JWST Composite Constitution

## Core Principles

### I. Colour Fidelity

The colour of each filter in the final image MUST come from its entry in the filter table and
MUST survive composition without hue drift.

- Each filter contributes `intensity × filter colour`; contributions are combined additively
  (or in a perceptual space such as Oklab with circular hue handling), never by averaging hue
  as a linear number or by interpolating complementary colours in RGB.
- Brightness stretches MUST act on total intensity and scale R, G and B by the same factor
  (Lupton-style), so stretching changes brightness but not hue or saturation.
- Colour maps MUST NOT encode hue changes into the dark end of the ramp (dimmed orange reads as
  brown); faint signal is dim, not a different colour.
- Masks gate where a layer appears; they MUST NOT carry arbitrary per-source intensity.
  Segmentation maps become binary (label > 0), optionally feathered.

Rationale: the purpose of the project is that colour encodes wavelength. Muddy or brown output
means that information has been destroyed.

### II. Linear Float Data Path

Image data MUST stay as linear float32 from FITS read to final composition.

- Exactly one display stretch is applied, at the end of composition.
- 8-bit PNG (or other quantised formats) is used only for final outputs and optional previews,
  never as the hand-off format between pipeline steps. Intermediates are float32 FITS or `.npy`.
- Composition MUST NOT renormalise after every layer; layer order may affect blending only where
  the chosen blend mode is intentionally order-dependent.

Rationale: repeated quantisation and renormalisation lose dynamic range and make results depend
on processing order rather than on the data.

### III. Single Source of Filter Truth

All filter metadata (name, instrument, wavelength range, display colour) MUST live in one table.

- Filter and instrument are read from the FITS header, with the file name as fallback only.
- No secondary lists may duplicate or contradict the table.
- An unknown filter MUST produce a clear warning and a visible, documented fallback; it MUST NOT
  silently route to a different colour scheme.

Rationale: the brown-overlay defect came from a filter list and a colour table that disagreed.

### IV. Modular Library, Thin CLI

Processing logic lives in an importable package; scripts are thin.

- Importing any module MUST have no side effects: no reading `sys.argv`, no calling `main()`,
  no file I/O at import time.
- No mutable module-level global state; configuration is passed explicitly.
- No circular imports between modules; dependencies flow one way
  (filters/io → stretch/colour/mask/blend → pipeline → CLI).
- A single command-line entry point runs any subset of pipeline steps on a target directory.
- Dead code and commented-out alternatives are removed, not kept inline; history lives in git.

Rationale: the baseline's tangled utility modules make every change risky and hard to test.

### V. Reproducible and Non-Destructive

- Raw downloaded data MUST never be modified or deleted by the pipeline.
- User-edited files (layer configs) MUST never be overwritten without an explicit flag;
  generators write new files or refuse.
- Given the same inputs and config, the pipeline MUST produce the same output.
- Each step MUST skip itself when its outputs are newer than its inputs, unless forced.
- Configs are validated on load: unknown keys, blend modes or files fail fast with a clear
  message before any slow work starts.

Rationale: reprojection is slow and hand-tuned configs are valuable; neither should be lost or
recomputed by accident.

### VI. Tested Image Maths

- Pure functions (filter parsing, colour mapping, stretches, masks, blend modes) MUST have
  automated `pytest` tests using small synthetic arrays.
- Colour behaviour MUST be covered by property tests, for example: a filter colour composited
  onto black keeps its hue; a stretch preserves RGB ratios; a binary mask never darkens unmasked
  pixels.
- Any change to colour, stretch, mask or blend behaviour MUST include a before/after render of
  at least one reference target, attached to the commit or pull request.
- Ad hoc experiment scripts live under `experiments/` and are not mistaken for tests.

Rationale: visual output is easy to break silently; cheap numeric tests catch regressions before
a multi-gigabyte run does.

## Technical Constraints

- Language: Python 3, with dependencies declared in `pyproject.toml`. Core stack: numpy, scipy,
  astropy, reproject, scikit-image, pillow, pyyaml. Every declared dependency MUST be used;
  unused imports (e.g. `xgboost`) are removed.
- Data: FITS inputs and generated images are never committed to git. The repository holds code,
  docs, specs and per-target layer configs only.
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

**Version**: 1.0.0 | **Ratified**: 2026-12-07 | **Last Amended**: 2026-12-07
