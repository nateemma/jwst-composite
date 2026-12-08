# Data Model: Fixed LRGB Pipeline with Same-Filter Merging

Replaces 001's `LayerSpec`/`CompositeConfig`; `Exposure`, `Filter`, `Palette`, `AlignedLayer`
are as in 001 except where noted.

## Settings (from optional `<target>/jwstcomp.yaml`)

| Field | Type | Default | Constraints |
|-------|------|---------|-------------|
| `exclude` | tuple[str, ...] | () | each a file stem (optionally with `_i2d.fits`) or filter name present in the target; case-insensitive |
| `filter_weight` | dict[str, float] | {} | keys: filter names present in the target; values 0 ≤ w ≤ 5 |
| `colour_strength` | float | 1.0 | 0 ≤ s ≤ 3 |
| `colour_signal` | (float, float) | (50, 99) | 0 ≤ lo < hi ≤ 100 |
| `stretch.soft` | float | 0.1 | 0 < soft ≤ 10 |
| `stretch.white_percentile` | float | 99.8 | 50 ≤ v ≤ 100 |
| `stretch.black_percentile` | float | 10 | 0 ≤ v ≤ 50 |
| `crop` | str | `nircam` | `nircam`, `data` or `none` |
| `palette` | str | `rank` | `rank` or `table` |
| `path` | Path \| None | None | the file it came from, if any |

Unknown keys are errors.

## FilterGroup

| Field | Type | Constraints |
|-------|------|-------------|
| `filter` | Filter | present in the target, not excluded |
| `stems` | tuple[str, ...] | its non-excluded exposure stems, sorted; ≥ 1 |
| `weight` | float | from `Settings.filter_weight`, default 1.0 |

## MergedLayer (`aligned/merged[/preview<N>]/<FILTER>.fits`)

`AlignedLayer` format (no mask) with:

| Field | Value |
|-------|-------|
| `stem` | `merged_<FILTER>` |
| `filter` | the group's filter |
| `data` | float32 over the union box of the files; `Σ wᵢdᵢ / Σ wᵢ`; NaN where no file has data |
| `clip` | the files' shared clip range; files with different ranges are an error |
| `fingerprint` | the files' alignment fingerprint |
| `MERGEVER` | merge-rule version (int) |
| `MERGEIN` | hash of the sorted input stems |

Up to date ⇔ exists, `MERGEVER` and `MERGEIN` match, and mtime ≥ every input file's mtime.

## AlignedLayer (changed)

`mask` removed; `FORMAT_VERSION` = 4.

## Outputs

| File | Content |
|------|---------|
| `<target>/background[_preview].png` | stretched background |
| `<target>/composite[_preview].png` | stretched LRGB composite |
| `composites/background[_preview<N>].fits` | linear background (white-percentile luminance = 1) |
| `composites/composite[_preview<N>].fits` | linear composite; header `RENDERFP` |

`RENDERFP` = hash of render version, `Settings` fields other than `exclude`, and the merged
files' names and mtimes. Compose is up to date ⇔ both PNGs exist, are newer than
`composite.fits`, and `RENDERFP` matches.
