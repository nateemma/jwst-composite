# Contract: Target settings (`<target>/jwstcomp.yaml`, optional)

Replaces 001's per-file layer configs (`config*.yaml`), which are no longer read: if any exist
the pipeline logs one warning per target and ignores them. The pipeline never writes this file.

```yaml
exclude:                       # optional: file stems (with or without _i2d.fits) or filter names
- jw01947-o003_t011_miri_f1130w
- F2550W
filter_weight:                 # optional: filter → weight, 0–5 (default 1); scales the filter in
  F2550W: 0.5                  #   both background and colour
colour_strength: 1.0           # optional, 0–3: colour saturation in the composite
colour_signal: [50, 99]        # optional: percentiles of colour brightness, no colour → full
stretch:                       # optional, as in 001; applies to background and composite
  soft: 0.1
  white_percentile: 99.8
  black_percentile: 10
crop: nircam                   # optional: nircam | data | none (001 meaning)
palette: rank                  # optional: rank | table (001 meaning)
```

Names are case-insensitive. Every problem (unknown key, unknown stem or filter, weight for an
absent filter, value out of range, bad YAML) is reported together before any step runs, with
exit code 2.

## What the pipeline makes

1. One merged layer per filter (all instruments), from the non-excluded files of that filter.
2. `background.png`: the merged NIRCam filters added in palette colours × filter weight (all
   filters if the target has no NIRCam data left).
3. `composite.png`: brightness of the background, colour of all merged filters (LRGB).

Linear versions are kept in `composites/` for inspection.
