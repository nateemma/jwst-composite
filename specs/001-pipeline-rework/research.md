# Research: Pipeline Rework

Facts gathered from the repository and machine (2026-12-07):

- 14 targets, 2.9–39 GB each; 8–46 `i2d` files per target.
- Mosaics are large: NGC628 is 14062 × 22406 px (315 Mpx). One float32 layer = 1.26 GB in
  memory; an RGB float32 accumulator = 3.8 GB.
- Machine: 64 GB RAM, 10 cores, 116 GB free disk. Python 3.12 (pyenv default), 3.11, 3.14 and `uv`
  available.
- Existing configs (31 files) use: blend modes `color_mix` (104 layers), `color` (54), `custom_normal`
  (34), `hue_mix` (30), `normal` (29), `custom_overlay` (18), `screen` (12), `custom_lighten` (3);
  `map` values `background`, `custom_cool`, `afmhot` and filter names; sources `nircam.png`,
  `background.png`, `composite.png` and `*_img.png`.

---

## R1. Colour model

**Decision**: Each filter's greyscale intensity `I` (linear, 0–1) is colourised as `I × c`, where `c`
is the filter's table colour (RGB, 0–1). Layers are combined in this un-stretched space. One final
Lupton-style stretch maps the result to display values:

1. `L = (R + G + B) / 3`
2. `b, w = percentile(L inside footprint, black_percentile, white_percentile)`;
   `x = max(L − b, 0) / (w − b)`
3. `f(x) = asinh(x / soft) / asinh(1 / soft)`
4. `RGB' = RGB × f(x) / L` (with `RGB' = 0` where `x = 0`), so the pixel's luminance becomes `f(x)`
5. If `max(RGB') > 1` for a pixel, divide all three channels by that maximum.

Defaults (tuned on NGC628, see validation.md): `soft = 0.1`, `white_percentile = 99.8`,
`black_percentile = 10`. Without a black point the faint, noisy sky across the whole NIRCam field
was lifted to a uniform yellow-green veil.

The stretched values are written directly as 8-bit display values (no separate sRGB gamma), as
`astropy.visualization.make_lupton_rgb` does.

**Rationale**: Every step scales a pixel's three channels by the same factor, so hue and saturation
are preserved exactly (SC-001), and faint signal stays in its filter colour instead of turning
brown (Principle I). Skipping a gamma step keeps channel ratios exact in the output file.

**Alternatives considered**:
- Per-filter colour ramps (current code): bake brightness into hue; dark orange reads as brown.
- `make_lupton_rgb` directly: takes exactly three images (R, G, B), not N filters with arbitrary
  colours and blend modes; we reuse its maths instead.
- Oklab/Oklch blending: perceptually nicer, but interpolating between complementary colours still
  passes through grey; not needed once combination is additive.

## R2. Blend modes and legacy names

**Decision**: Blend modes act on un-stretched RGB with a layer weight
`α = opacity × mask × footprint (× gate)`. Every mode is `out = base + α × (blend(base, layer) − base)`.

| Mode | `blend(b, s)` | Notes |
|------|---------------|-------|
| `add` | `b + s` | Default for generated configs. Values may exceed 1 before the stretch. |
| `screen` | `b + s − min(b,1)·min(s,1)` | Never darker than either input. |
| `normal` | `s` | Covers the base. |
| `lighten` / `darken` | `max(b,s)` / `min(b,s)` | Per channel. |
| `multiply` | `b·s` | |
| `overlay`, `soft_light` | standard formulas on values clipped to 0–1 | |
| `subtract` | `max(b − s, 0)` | |

Legacy names are accepted and mapped, with a one-time warning per config:

| Legacy | New | Why |
|--------|-----|-----|
| `color`, `color_mix`, `color_ave`, `hue`, `hue_mix`, `saturation` | `screen` | These averaged hue or interpolated complementary colours, which is the brown defect. `screen` adds the layer's colour without darkening. |
| `luminosity` | `normal` | Closest behaviour without hue replacement. |
| `custom_normal`, `custom_overlay`, `custom_soft`, `custom_lighten`, `custom_screen` | `normal`, `overlay`, `soft_light`, `lighten`, `screen` with `gate: true` | The `custom_` variants only differed by skipping dark pixels. |
| `dark_normal`, `dark_multiply`, `dark_overlay`, `dark_soft` | same base mode with `gate: true` | Same reason. |
| `divide` | removed → error with suggestion | Unused in any config; unstable near zero. |

`mask_blacks` is renamed `gate` (legacy key accepted). A gated layer only blends where the linear
luminance of both the layer (already 0–1) and the base (divided by its 99.5th percentile, so it is
also roughly 0–1) exceeds `gate_threshold`. The default 0.13 matches the old 0.15 threshold,
because the old per-image stretch `asinh(x)/asinh(1)` maps 0.13 to about 0.15. The final stretch
cannot be used here because it is only known after all layers are combined.

**Rationale**: Keeps all 31 existing configs loading (SC-007), removes every code path that caused
hue drift, and shrinks 30 modes to 10.

**Alternatives considered**: Reproducing the old HSV modes exactly (keeps the defect); Oklch hue
interpolation for `color` (still muddy between complementary hues, and more code).

## R3. Segmentation masks

**Decision**: Reproject the `segm` label map with nearest-neighbour interpolation, then
`mask = label > 0`. Optionally soften edges with a Gaussian blur (`feather` pixels, default 2).
Store as `uint8` (0–255) alongside the aligned layer.

**Rationale**: Binary masks show every source at equal strength (SC-003). Nearest-neighbour keeps
label boundaries crisp; the current bilinear reprojection of label IDs invents in-between labels.

**Alternatives**: Normalised label IDs (current, wrong); storing labels (no consumer needs IDs).

## R4. Intermediate format and disk budget

**Decision**: One FITS file per aligned exposure in `<target>/aligned/`, containing:
- `SCI`: float32 linear intensity, 0–1, NaN outside the footprint, tile-compressed **losslessly**
  (`GZIP_2`, `quantize_level=0`).
- `MASK`: uint8 segmentation mask (if a `segm` file exists), tile-compressed.
- Header: mosaic WCS, `FILTER`, `INSTRUME`, source file name, clip limits, pipeline format
  version, and an input fingerprint (R6).

Composites that other configs may use as a source are also written un-stretched to
`<target>/composites/<name>.fits` (float32 RGB cube, lossless compression), normalised so that the
`white_percentile` luminance is 1.

**Rationale**: Float32 FITS satisfies Principle II and keeps the mosaic WCS with the data (viewable
in DS9). Uncompressed, 14 layers of NGC628 would need ~18 GB; most of each MIRI layer is outside
its footprint, and lossless tile compression stores those regions almost for free. The size will be
measured on NGC628 during implementation; with 116 GB free, processing one target at a time is
safe.

**Alternatives**: `.npy` (no WCS, no compression); float16 (violates Principle II); uint16 with
BSCALE (too few levels for faint structure).

## R5. Brightness scaling at alignment

**Decision**: Per filter, clip limits are the 0.5th and 99.5th percentiles of finite pixels, taken
over all `i2d` files of that filter (as the current code does). Data is scaled with
`(x − lo) / (hi − lo)` and clipped to 0–1 (fixes the divide-by-`vmax` bug, FR-009). No stretch is
applied at alignment. NaN holes inside the footprint (saturated cores) are set to 1; NaN outside
the footprint stays NaN.

## R6. Up-to-date checks and atomic writes

**Decision**:
- **Align**: the mosaic grid depends on *all* inputs, so the step computes a fingerprint (sorted
  input file names, sizes, mtimes + format version + alignment options). Each aligned file stores
  it; the step is up to date when every expected file exists with a matching fingerprint.
- **Configs**: writes only missing config files; never overwrites without `--force`.
- **Compose**: per config, up to date when the PNG (and linear composite, if any) is newer than the
  config file and every source it references. Configs are rendered in dependency order, so an
  upstream composite is refreshed first.
- All outputs are written to `name.tmp` then renamed, so an interrupted run never leaves a file that
  looks complete.

## R7. Composites as sources and dependency order

**Decision**: A layer `file` may name another composite (`nircam.png`, `background.png`,
`composite.png`, or any `<name>.png` produced by a config in the same target). It resolves to
`composites/<name>.fits`. The compose step builds a graph from these references, renders in
topological order, and reports cycles as config errors. `nircam` and `composite` become ordinary
generated configs (`config_nircam.yaml`, `config_composite.yaml`) instead of special scripts.

Applying `color: true` or a `map` colour to a composite colourises its luminance (used by the
existing `map: background` layers).

## R8. Colour overrides (`map` key)

**Decision**: `colour` (new key; `map` accepted as legacy) may be a filter name (use that filter's
colour), an `[r, g, b]` list, or one of the named colours `background` (0.45, 0.42, 0.50 — the old
background map's mid-tone, rescaled so its brightest channel is 1) and `custom_cool`. Matplotlib
colormap names such as `afmhot` are not hue-preserving; they produce a warning and fall back to the
layer's filter colour.

## R9. Filter table and identification

**Decision**: One table in `filters.py`: name → instrument, (min, pivot, max) wavelength in nm,
display colour (from the current `jwst_filters` table). Filter and instrument come from the `SCI`/
primary FITS header (`FILTER`, `PUPIL`, `INSTRUME`); file-name parsing is the fallback. NIRCam
`CLEAR-Fxxx` and `Fxxx-BRIGHTSKY` variants normalise to the bare filter. Unknown filters log a
warning and use neutral grey (0.8, 0.8, 0.8). The existing F150W2 colour has a typo (`98` for
`0.98`); fixed.

## R10. Orientation

**Decision**: Use the mosaic WCS from `find_optimal_celestial_wcs` (north up, east left) and
write PNGs with FITS row 0 at the bottom (`flipud` on save). This replaces the current
per-source-file flip heuristic, which flips using the *source* WCS after the data is already in the
mosaic frame. Outputs may be mirrored relative to old renders; the new orientation is the correct
sky orientation.

## R11. Memory

**Decision** (revised after measuring NGC628: 37 GB align, 31 GB compose):

- Aligned layers are cutouts (format 2), so align, disk and compose scale with each exposure's
  coverage, not the whole mosaic.
- Align reprojects in strips of 1024 mosaic rows straight into float32 output
  (`output_array`), with `roundtrip_coords=False` (identical output for these fields, half the time).
- Compose keeps the image as three float32 planes, blends one channel at a time and only inside
  each layer's cutout, and stretches straight to 8-bit (`stretch.display_uint8`). Percentile
  statistics use a fixed-stride sample of ≤ 4 M pixels.
- Exposures are aligned, and independent configs composed, in parallel worker processes. The
  number (`--jobs`) defaults to the most that fit in 60% of RAM by a per-job estimate, capped
  by CPU cores, so the same command is safe on a 16 GB machine and fast on 64 GB. A `--preview N` option block-averages every layer by N on load (e.g. N = 8 gives
a 1758 × 2800 image in seconds) and writes `<name>_preview.png`.

## R12. Packaging, CLI, logging, tests

**Decision**:
- `src/jwstcomp/` package with `pyproject.toml` (setuptools); Python ≥ 3.11; console script
  `jwstcomp` and `python -m jwstcomp`.
- CLI built with stdlib `argparse` (no extra dependency).
- Core dependencies: numpy, scipy, astropy, reproject, pyyaml, pillow. Dropped from the core:
  scikit-image, opencv-python, blend_modes, psd-tools, matplotlib, xgboost; matplotlib is an
  optional `experiments` extra.
- stdlib `logging`; `-v`/`-q` set the level.
- `pytest` with synthetic arrays for unit tests, plus an integration test that builds a tiny
  synthetic target (two 64 × 64 FITS images with WCS and segmentation maps) and runs all steps.
- Local environment: `uv venv` + `uv pip install -e '.[dev]'` (`.venv/` is git-ignored).

## R13. Legacy code

**Decision**: Move every existing top-level `.py` into `experiments/legacy/` (they import each other
by bare module name, so they keep working together when run from that folder). Delete
`genall.sh` and `process_subdirs.sh` (replaced by `jwstcomp run --all`). `run_pipeline.sh` becomes a
one-line wrapper around `jwstcomp run`.

## R14. Measuring "brown" (SC-002)

**Decision**: A pixel is brown when, in HSV of the 8-bit output, hue is 345°–50°, saturation is
0.20–0.90 and value is 0.05–0.50 (dim warm tones: maroon, rust, brown).

*Revised during implementation (T023), before any new render was measured*: the first definition
(hue 15°–45°, i.e. orange only) found almost no brown in the baseline renders, because the muddy
tones there are mostly maroon and mauve-brown (e.g. M16's pillars). The range was widened to
include dim reds. `tools/colour_report.py`
reports the brown fraction of an image and of a before/after pair. Baseline:
`NGC628/NGC628_full_01.png` from the old pipeline.

## R15. Palette and cropping (after NGC628 validation)

**Decision (palette)**: `palette.Palette` assigns each filter a colour from the filters present in
the target (read from the aligned layers' headers). Present filters sorted by pivot wavelength
get hue `240° × (1 − i / (n − 1))` (blue → red), HSV saturation 0.85, value 1. A filter that is
not present (e.g. `colour: F444W` in a config) is placed by interpolating its log pivot
wavelength between the ranks of its neighbours, clamped to the ends. One filter → white.
`palette: table` uses the table colours. Hue stops at red (0°) so magenta never appears, which
keeps "redder = longer" unambiguous.

**Alternatives considered**: fixed log-wavelength hue across all of JWST (NIRCam-only targets
become all green/cyan); rank within each instrument (natural white starlight, but NIRCam and
MIRI colours overlap); saturating the table (NGC628 still yellow-green). Rendered side by side
for the owner, who chose rank within the target.

**Decision (cropping)**: each aligned layer records the mosaic box of its finite data
(`DATAY0`… keys). A config's frame is the union of those boxes over the target's NIRCam layers
(`crop: nircam`, default; falls back to all layers if there is no NIRCam), over all layers
(`data`) or the whole mosaic (`none`). Composition allocates only the frame. Linear composites
record their origin in the mosaic like aligned layers, so a config can use a composite with a
different frame: it is placed by position and clipped.
