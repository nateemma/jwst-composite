# Research: Fixed LRGB Pipeline with Same-Filter Merging

## R1. LRGB combination formula

**Decision**: with `B` the background (linear RGB, planar), `L_B = mean_c(B_c)`, `C` the colour
image and `L_C = mean_c(C_c)`:

```
chroma_c  = C_c / L_C                     (mean 1; 1 where L_C ≤ 0)
chroma'_c = 1 + k·(chroma_c − 1)          k from R2
out_c     = (1 − w)·B_c + w·L_B·chroma'_c  w from R3
```

`mean_c(out) = L_B` exactly, and `w = 0` returns `B`. Implemented in place: the colour planes
become `g_c = w·chroma'_c`, then `out_c = (1 − w)·B_c + L_B·g_c` overwrites `B_c` strip by strip.

**Rationale**: the project's luminance is the channel mean (the stretch acts on it), so with the
same stretch settings the composite's display brightness equals the background's (FR-007,
SC-001). Ratio-preserving, no second colour space.

**Alternatives**: the prototype used the 8-bit stretched background — rejected (Principle II).
Oklab L/ab replacement — non-linear on linear data, and its L is not what the stretch uses.

## R2. Colour strength and its bound

**Decision**: `colour_strength` `s` (0–3, default 1). Per pixel
`k = min(s, 2/(max_c chroma − 1), 1/(1 − min_c chroma))`, each bound applied only where its
denominator > 0. Keeps every channel in `[0, 3·L]` (no negatives, no beyond-primary peaks) by
moving along the line to white at constant hue and luminance (constitution v1.2.0). For `s ≤ 1`
the bounds never bind.

## R3. Colour strength map `w`

**Decision**: `w = clip(asinh(10·(L_C − lo)/(hi − lo)) / asinh(10), 0, 1)`, `lo`/`hi` the
`colour_signal` percentiles (default 50, 99) of positive `L_C` inside the colour footprint;
`w = 0` outside the colour footprint.

**Rationale**: as in the accepted prototype: the median (sky/noise) gets no colour, the 99th
percentile full colour, the asinh rise colours moderately bright diffuse emission. Unit-free,
monotonic, deterministic (FR-004).

**Alternatives**: ERR-based S/N — not carried into aligned layers; passes gradients and stripes
(2026-12-08 mask work). Hard threshold — visible edges.

## R4. Merge weights

**Decision**: file weight at a pixel = `EFFEXPTM × taper`; `EFFEXPTM` from the `_i2d.fits`
primary header (1.0 if absent); `taper = clip(d / 64, 0.02, 1)` with `d` the distance in
full-resolution mosaic pixels (÷ preview factor for previews) to the file's footprint edge.
Merged = `Σ wᵢdᵢ / Σ wᵢ` over files with data. A pixel covered by one file equals that file.

**Rationale**: exposure time is available for every file without new align outputs; the taper
hides small background offsets between MIRI tiles. All files of a filter already share one clip
range (`align.clip_limits`, FR-010); merge checks it and refuses mismatches.

**Cost**: exact distance transform of a 15 000² footprint needs ~2 GB float64; computed on the
footprint reduced 8× and upsampled (order 1): ≤ 8 px error on a 64 px ramp.

**Alternatives**: per-pixel WHT maps (needs another reprojection per file in align); equal
weights (ignores depth differences between programmes).

**Amendment (validation, 2026-12-08) — background matching.** Real data showed files of one
filter on very different pedestals: in NGC628 the two jw02107 F770W mosaics sit ~0.42 (normalised
units) above jw01783, ~9× its median; in CassiopeiaA the six small F770W tiles sit ~0.06 above the
large o001 mosaic. The taper alone then left 8–12 % steps at file edges. Decision: before
averaging, shift each file by a constant so it agrees with its overlaps — median of the pixel
differences in each pairwise overlap (≥ 200 px), files joined through the largest overlaps
(maximum spanning tree) starting from the file with the lowest 5th-percentile level, which keeps
its level; files overlapping no matched file keep theirs. Values are floored at 0 after the
shift. `MERGE_VERSION` 2. Result: largest-sample edge steps ≤ 2–3 % (NGC628 12 % → 2.7 %).
Alternatives: a least-squares fit of all offsets (better with loops of overlaps; not needed for
the tile layouts seen); multiplicative matching (the differences are pedestals, not gains).

## R5. Steps, files and up-to-date checks

**Decision**: steps `align → merge → compose`.

- `align`: unchanged except segmentation maps are no longer reprojected (R8).
- `merge`: per filter, `aligned/merged/<FILTER>.fits` (previews:
  `aligned/merged/preview<N>/<FILTER>.fits`, built from the preview-cached aligned files).
  Header `MERGEVER` (rule version) and `MERGEIN` (hash of the merged file stems). Up to date ⇔
  both match and the file is newer than every input file. Filters run in parallel processes
  (`resources.auto_jobs`, ≈ 12 B per union-box pixel).
- `compose`: writes `background.png`, `composite.png` (`_preview` suffix for previews) and the
  linear `composites/background.fits`, `composites/composite.fits`. The linear composite header
  carries `RENDERFP` = hash of (render version, settings that affect images, merged files'
  names and mtimes). Up to date ⇔ both PNGs exist and are newer than the linear file, and
  `RENDERFP` matches.

**Rationale**: fingerprints instead of mtimes for settings, so only the affected step reruns
(FR-014): exclusions are part of `MERGEIN`; weights/stretch/colour/crop/palette only of
`RENDERFP`.

## R6. Settings file

**Decision**: optional `<target>/jwstcomp.yaml`:

```yaml
exclude: [jw01947-o003_t011_miri_f1130w, F2550W]   # file stems or filter names
filter_weight: {F2550W: 0.5}                     # 0–5, default 1
colour_strength: 1.0                             # 0–3
colour_signal: [50, 99]                          # percentiles, 0 ≤ lo < hi ≤ 100
stretch: {soft: 0.1, white_percentile: 99.8, black_percentile: 10}
crop: nircam                                     # nircam | data | none
palette: rank                                    # rank | table
```

All keys optional; unknown keys/names and out-of-range values are collected and reported before
any work (FR-013). Stem and filter matching is case-insensitive; `exclude` accepts a stem with
or without `_i2d.fits`. A filter weight for a filter not in the target is an error.

**Alternatives**: keeping per-file layer configs as an advanced option — rejected by the owner
(one consistent approach).

## R7. Background composition

**Decision**: background = `Σ_f weight_f · merged_f · palette_colour_f` over NIRCam filters
(all filters if none remain after exclusions), on the crop frame. Colour image = the same sum
over all filters. Both are normalised by the same rule as 001 (white-percentile luminance of the
background = 1; the colour image needs no normalisation as only its chromaticity and percentiles
are used). The palette spans all filters of the target (so NIRCam filters take the blue end,
as now).

**Memory**: background acc (3 planes) + colour acc (3) + `w` + `L_B` = 8 float32 planes
(32 B/px), under the 40 B/px compose budget.

## R8. Removing masks and layer configs

**Decision**: delete `config.py` (layer configs, generation), `blend.py`, `masks.py`, the
segmentation part of `align.py`, `compose.py`'s layer-stack machinery, and their tests. Keep
`fields.py` (coronagraph windows are removed from the data itself). `AlignedLayer.mask` is
dropped from the format (`FORMAT_VERSION` 4; files are re-aligned anyway). Existing
`config*.yaml` files trigger one warning per target and are otherwise ignored.

**Rationale**: Principle IV (dead code is removed); masks were the root of two defect classes.
