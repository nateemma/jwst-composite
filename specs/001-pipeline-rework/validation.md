# Validation: NGC628 (2026-12-07)

Machine: 10-core Apple silicon, 64 GB RAM. Mosaic 14062 × 22406 (315 Mpx), 14 exposures
(4 NIRCam, 10 MIRI).

## Colour (SC-001, SC-002)

`tools/colour_report.py baseline/NGC628/NGC628_full_01.png NGC628/NGC628_full_01.png --rotate-before 180`

| | Brown | Grey | Median saturation |
|---|---|---|---|
| Old pipeline (`NGC628_full_01`, legacy config unchanged) | 9.02% | 13.1% | 0.19 |
| New pipeline (same config) | 0.04% | 4.6% | 0.36 |

Brown reduced by 99.6% (target ≥ 75%). The config used `color`/`hue_mix` blends, which load with
grouped warnings and map to `screen`.

Observation: with the filter-table palette, 85% of saturated pixels are yellow-green. All four
NIRCam filters (F200W–F360M) are table colours between green-cyan and orange, so the stellar
continuum sums to yellow-green. A demo config with the NIRCam filters spread blue → red (passed
as `colour:` overrides, no code change) gave a blue/cyan/orange image. Palette choice is the
owner's; the table stays authoritative (Principle III).

## Stretch tuning

Initial defaults (`soft 0.05`, no black point) lifted the faint sky across the whole NIRCam
field into a uniform yellow-green veil. A black point was added (`black_percentile`, hue-safe:
applied to luminance only). Defaults are now `soft 0.1`, `white_percentile 99.8`,
`black_percentile 10`, chosen by comparing four settings on the preview composite.

## Timings (SC-003, SC-004, SC-006)

| Step | Time | Peak memory |
|---|---|---|
| align, 14 layers (bounding-box reprojection) | 1410 s | 36.8 GB |
| compose all 4 configs, full resolution | 542 s | 30.7 GB |
| compose `--preview 8`, first run (builds cache) | 98 s | |
| compose `--preview 8`, cached | 13 s | |
| no-op `jwstcomp run NGC628` | 1.1 s | |
| `jwstcomp check --all` (31 configs, 14 targets) | 1.1 s | |

Aligned layers: 1.9 GB on disk (lossless compressed float32), vs ~17 GB uncompressed.

Before bounding-box reprojection, alignment ran at ~4 min per layer over the full grid.

## Follow-ups

- Peak memory is high (37 GB align, 31 GB compose). A 16–24 GB machine would swap. Candidates:
  compose in row strips; avoid full-grid float32 temporaries in align.
