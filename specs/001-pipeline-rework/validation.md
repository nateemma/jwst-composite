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

## Memory and parallelism rework

Aligned layers became cutouts (format 2); align reprojects in strips; compose works on planar
float32, blends in threaded row strips, stretches strip-wise to 8-bit; linear composites are
written on a background thread with gzip level 1 (bit-identical data, ~6% larger, 3.4× faster).
Peak memory is summed over all worker processes (sampled every 2 s).

| Step | Before | After, `-j 1` | After, default jobs |
|---|---|---|---|
| align, 14 layers | 1410 s, 36.8 GB | 586 s, 11.5 GB | 192 s, 26.8 GB (4 at a time) |
| compose, 4 configs | 542 s, 30.7 GB | 118 s, 10.9 GB | 88 s, 19.4 GB (2 at a time) |

Output unchanged: brown 0.04%, grey 4.6%, median saturation 0.36. Default job counts come from
a per-job memory estimate and 60% of RAM, so a 16 GB machine runs one job at a time.

Cutout sizes show why the NGC628 mosaic is 14062 × 22406: the `c1019` MIRI products are a
combined mosaic of several pointings spanning 97% of the grid (18% covered); the NIRCam data
covers 22% of it. The rendered images are therefore mostly empty below the galaxy.

## Palette and cropping (Constitution v1.1.0)

The owner compared NGC628 previews with four palettes (table, fixed JWST-wide log scale, rank
within the target, rank within each instrument) and chose rank within the target, cropped to
the NIRCam area. `jwstcomp filters NGC628` lists the colours: F200W blue → F2100W red.

Full resolution, `config.yaml` unchanged except for defaults; the old image is rotated 180° and
cropped to the same 7280 × 9465 frame (rows 11563–21028, columns 3679–10959 of the mosaic):

| | Brown | Grey | Median saturation |
|---|---|---|---|
| Old pipeline | 8.97% | 13.1% | 0.19 |
| New (rank palette, crop nircam) | 0.03% | 0.1% | 0.83 |

Starlight (NIRCam F200W–F360M: blue → sea green) sums to cyan; MIRI dust and star formation
(green → red) shows yellow to orange. Cropping cut compose times further (nircam 12 s,
background 16 s, NGC628_full_01 32 s, composite 33 s). Full test suite: 23 s (SC-008).

## All targets (T045)

`jwstcomp run --all` from scratch (aligned layers rebuilt for all 13 other targets): exit 0, every
config rendered, no failures. Align 24–500 s per target (CassiopeiaA, 46 layers, slowest); compose
9–111 s per config. Aligned layers 0.5–5.1 GB per target.

Brown fraction of `<target>_full_01.png` is ≤ 0.1% for 11 of 14 targets; Cartwheel 7.1%,
NGC7320 1.4%, WR124 0.7%. In those three the "brown" pixels are artefacts, not hue mixing:

- Cartwheel: the second F2550W pointing (jw02754-o002) is shown as a solid red tile outside the
  galaxy; its segmentation mask covers the whole noisy tile.
- NGC7320: orange outlines along MIRI tile edges (F1000W/F1130W).
- WR124: dark orange MIRI nebulosity around the star; the NIRCam-dominated image is mostly white.

Open: with the rank palette, targets with six NIRCam filters come out mostly cyan/green, because
blue→yellow-green NIRCam layers sum to cyan and dominate the area.
