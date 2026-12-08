# Data Model: Pipeline Rework

All entities are plain Python dataclasses (frozen where noted) in the `jwstcomp` package.

## Filter (`filters.py`, frozen)

| Field | Type | Notes |
|-------|------|-------|
| `name` | str | Canonical, upper case, e.g. `F444W`. |
| `instrument` | `"NIRCAM"` \| `"MIRI"` | |
| `wavelength_nm` | (min, pivot, max) | From the current table. |
| `colour` | (r, g, b), each 0–1 | Display colour; the only source of filter colour. |

- `FILTERS: dict[str, Filter]`: the single table (FR-021).
- `lookup(name) -> Filter`: normalises `CLEAR-F200W`, `F560W-BRIGHTSKY`, lower case; unknown →
  warning + `Filter(name, instrument="UNKNOWN", colour=(0.8, 0.8, 0.8))`.
- Validation: every colour channel in 0–1; max channel > 0.

## Exposure (`fitsio.py`)

One calibrated input image.

| Field | Type | Notes |
|-------|------|-------|
| `path` | Path | The `*_i2d.fits` file. |
| `segm_path` | Path \| None | Matching `*_segm.fits` if present. |
| `filter` | Filter | From header, falling back to the file name. |
| `stem` | str | File name without `_i2d.fits`; names all derived files. |

`find_exposures(target_dir) -> list[Exposure]`, sorted by pivot wavelength then name. Data and WCS
are read on demand (`read_data(exposure) -> (ndarray float32, WCS)`), never cached across steps.

## MosaicGrid (`align.py`, frozen)

| Field | Type | Notes |
|-------|------|-------|
| `wcs` | WCS | From `find_optimal_celestial_wcs` at the finest input pixel scale. |
| `shape` | (ny, nx) | |
| `fingerprint` | str | SHA-256 of sorted (name, size, mtime) of all inputs + format version + options. |

## AlignedLayer (`layers.py`)

Stored as `<target>/aligned/<stem>.fits` (format 2). Only the part of the mosaic the exposure
covers is stored: MIRI fields are often a few percent of a NIRCam mosaic.

| Field | Type | Notes |
|-------|------|-------|
| `data` | float32 (ny, nx) | Cutout of the mosaic. Linear 0–1; NaN outside footprint. |
| `mask` | uint8 (ny, nx) \| None | Same cutout. 0–255 soft-edged binary segmentation mask. |
| `origin` | (y, x) | Mosaic pixel of the cutout's first pixel (`ORIGINY`, `ORIGINX`). |
| `grid_shape` | (ny, nx) | Whole mosaic size (`GRIDNY`, `GRIDNX`). |
| `wcs` | WCS | Of the cutout; `grid_wcs` gives the mosaic's. |
| `filter` | Filter | |
| `clip` | (lo, hi) | Original data units. |
| `fingerprint` | str | Must equal the current MosaicGrid fingerprint to count as up to date. |

Derived: `footprint = isfinite(data)`, `box` (mosaic slices), `full_data()` / `full_mask()`.
Previews (`shrink(n)`) average n×n blocks of the *mosaic* grid so blocks line up across layers;
they are cached in `aligned/preview<N>/`.

## CompositeConfig and LayerSpec (`config.py`, frozen)

Loaded from `<target>/config*.yaml`; full schema in [contracts/layer-config.md](contracts/layer-config.md).

**CompositeConfig**: `name`, `path`, `default_blend`, `stretch` (`soft`, `white_percentile`),
`layers: list[LayerSpec]`, `warnings: list[str]` (legacy mappings applied).

**LayerSpec**: `source` (resolved: `AlignedSource(stem)` or `CompositeSource(name)`), `colour`
(`None` = filter colour / keep RGB, or (r, g, b)), `colourise: bool`, `mask: bool`,
`opacity: float 0–1`, `blend: BlendMode`, `gate: bool`, `gate_threshold: float`.

Validation (all before any slow work, FR-015):
- Unknown keys → error listing valid keys.
- Unknown blend mode → error listing valid modes and legacy names.
- `opacity` outside 0–1 → error.
- Source file missing (neither aligned stem nor composite name) → error naming the layer index.
- Composite reference cycle → error naming the cycle.
- Legacy key or blend name → accepted, recorded in `warnings`.

## Composite (`compose.py`)

Rendering result of one config.

| Output | Path | Content |
|--------|------|---------|
| Display image | `<target>/<name>.png` (`<name>_preview.png` in preview mode) | 8-bit RGB, stretched, north up. |
| Linear composite | `<target>/composites/<name>.fits` (`<name>_preview<N>.fits`) | float32 RGB cube, un-stretched, normalised to white percentile = 1, mosaic WCS. |

## Pipeline steps and state (`pipeline.py`)

```
            ┌──────────┐   aligned/*.fits    ┌─────────┐  config*.yaml  ┌─────────┐
 *.fits ──▶ │  align   │ ──────────────────▶ │ configs │ ─────────────▶ │ compose │ ──▶ *.png
            └──────────┘                     └─────────┘                └─────────┘
```

Each step reports one of: `ran`, `up-to-date`, `skipped (reason)`, `failed (error)`.

- `align`: up to date iff every exposure has an aligned file with the current fingerprint.
- `configs`: creates only missing `config_nircam.yaml`, `config_composite.yaml`,
  `config_background.yaml`, `config.yaml`; `--force` overwrites.
- `compose`: per config in dependency order; up to date iff outputs are newer than the config and
  all referenced sources.
