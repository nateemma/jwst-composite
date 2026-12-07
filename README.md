# JWST Composite Image Pipeline

Scripts that turn calibrated JWST imaging data (NIRCam and MIRI) into colour
composite images. Each filter is reprojected onto a common sky grid, coloured
by its wavelength, and layered into a final picture.

Each target lives in its own directory (`NGC628/`, `M16/`, `CassiopeiaA/`, …).
That directory holds the downloaded FITS files and, once the pipeline has run,
all of the intermediate and final PNGs.

---

## Set up

```sh
pip install astropy reproject numpy scipy scikit-image matplotlib pillow \
            opencv-python pyyaml blend_modes psd-tools xgboost
```

Notes:

- `xgboost` is not actually used. `CreateAlignedImages.py` imports it anyway,
  so the script fails without it. Delete the import to drop the dependency.
- `psd-tools` is only needed because `ImageUtils.py` imports it at module
  level (for the PSD export helpers).
- You only need the `jwst` calibration package and a CRDS cache if you want to
  re-run the STScI calibration pipeline yourself. The scripts here start from
  the Level-3 products that are already calibrated:

  ```sh
  export CRDS_PATH=$HOME/crds_cache
  export CRDS_SERVER_URL=https://jwst-crds.stsci.edu
  ```

## Getting data

Download Level-3 imaging products for your target from
[MAST](https://mast.stsci.edu/) into a new directory named after the target.
For each filter the pipeline expects these files:

| File                         | What it is                                     | Used for                               |
|------------------------------|------------------------------------------------|----------------------------------------|
| `jw…_<instr>_<filter>_i2d.fits`  | Resampled, calibrated science image (`SCI` extension + WCS) | The image data                         |
| `jw…_<instr>_<filter>_segm.fits` | Source segmentation map                         | Masks that pick out sources/structure  |
| `jw…_<instr>_<filter>_cat.ecsv`  | Source catalogue                               | Not used                               |

The filter name (for example `f444w` or `clear-f200w`) is parsed from the
file name, so keep the original MAST names. The instrument (`nircam` / `miri`)
is also taken from the file name.

---

## Running the pipeline

```sh
./run_pipeline.sh NGC628
```

Run it from the repository root and pass the target directory. It runs six
steps in order. Each step reads the previous step's output from the target
directory:

```
 *_i2d.fits, *_segm.fits
        │
        ▼  1. CreateAlignedImages.py
 *_img.png, *_segm.png              (greyscale, all on one shared sky grid)
        │
        ▼  2. CreateConfigFiles.py
 config_background.yaml, config.yaml
        │
        ▼  3. CreateNircamComposite.py
 nircam.png                         (coloured average of all NIRCam filters)
        │
        ▼  4. CreateFullComposite.py
 composite.png                      (masked average of all filters; standalone output)
        │
        ▼  5. CreateLayeredImage.py --config=config_background.yaml
 background.png                     (nircam.png + masked NIRCam highlights)
        │
        ▼  6. CreateLayeredImage.py            (uses config.yaml)
 <TARGET>_full_01.png               (background.png + coloured MIRI layers) ← final image
```

### 1. Align: `CreateAlignedImages.py <dir>`

Reads every `*.fits` file in the directory:

1. Collects per-filter statistics (0.5 and 99.5 percentiles) from the `i2d`
   images.
2. Finds the smallest pixel scale across all images and builds one mosaic WCS
   that covers every image (`reproject.find_optimal_celestial_wcs`).
3. Clips and normalises each image, then reprojects it onto the mosaic grid
   (`reproject_interp`). **This is the slow step.**
4. Fills NaN regions. The outer region becomes black. Holes inside the image
   (usually saturated star cores) become white.
5. Applies an asinh stretch and writes an 8-bit RGBA greyscale PNG. `_i2d` in
   the name becomes `_img`, and segmentation maps keep `_segm`.

All of the output PNGs have the same pixel dimensions and line up pixel for
pixel. Every later step depends on this.

### 2. Generate configs: `CreateConfigFiles.py <dir>`

Writes two starting layer configs (see [Layer configs](#layer-configs)):

- `config_background.yaml`: `nircam.png` as the base, plus each NIRCam
  `_img.png` coloured, masked, at opacity 0.4 with `custom_normal` blending.
- `config.yaml`: `background.png` as the base, plus each MIRI `_img.png`
  coloured, masked, at opacity 0.3 with `color` blending.

**Caution:** this step overwrites any configs you have already edited. If you
have tuned a target by hand, comment this line out of `run_pipeline.sh` or
copy your config somewhere safe first.

### 3. NIRCam composite: `CreateNircamComposite.py <dir>`

Loads every `*nircam*_img.png` and colours each one with its filter's colour
map (see [How colour is assigned](#how-colour-is-assigned)). It then adds them
together weighted by alpha, normalises the result, and saves `nircam.png`. This
image is the base of the background.

### 4. Full composite: `CreateFullComposite.py <dir>`

For every NIRCam and MIRI `_img.png`, this step:

1. Colours the image by filter.
2. Masks it with the matching `_segm.png`.
3. Overlays it on `nircam.png`.
4. Accumulates the result.

The average is stretched and saved as `composite.png`. No later step reads
this file. It is an alternative view of the data.

### 5 & 6. Layered images: `CreateLayeredImage.py [--config=FILE] <dir>`

This is a general layer compositor driven by a YAML config. The first layer is
placed on black. Each later layer is blended on top with its own blend mode and
opacity, and the result is renormalised after every layer. The output is
written to `<dir>/<name>.png`, where `name` comes from the config.

`run_pipeline.sh` calls it twice: once with `config_background.yaml` to make
`background.png`, then with `config.yaml` to make the final image.

---

## Layer configs

```yaml
name: NGC628_full_01          # output file name (without .png)
default_blend: hue_mix        # used for any layer that doesn't set `blend`
layers:
- file: background.png        # path relative to the target directory
  color: false                # colourise the greyscale image?
  mask: false                 # multiply by the matching _segm.png?
  opacity: 1.0
  mask_blacks: false          # skip blending where either layer is near black
  blend: normal
- file: jw02107-o039_t018_miri_f1130w_img.png
  color: true
  mask: true
  opacity: 0.3
  blend: color
  # map: F1130W               # optional: override the colour map
```

| Key           | Default          | Meaning |
|---------------|------------------|---------|
| `file`        | (required)       | Image to load, relative to the target directory. |
| `color`       | `false`          | Apply a colour map. The filter colour map is used unless `map` is set. |
| `map`         | (none)           | Colour map to use instead: a filter name (`F444W`), any matplotlib colour map name, or `background`, `custom_hot`, `custom_cool`. |
| `mask`        | `false`          | Multiply the layer by its segmentation mask (`_img` → `_segm`), so only detected sources and structure come through. |
| `opacity`     | `1.0`            | Opacity of the layer, from 0 to 1. |
| `mask_blacks` | `true`           | Only blend where both the base and the layer are brighter than a threshold. This stops dark areas from tinting the base. |
| `blend`       | `default_blend`  | Blend mode (see below). |

**Blend modes** (implemented in `LayerUtils.blend_images`):

- Standard: `normal`, `multiply`, `screen`, `overlay`, `darken`, `lighten`,
  `soft_light`, `add`, `subtract`, `divide`.
- Thresholded variants that leave dark pixels alone: `custom_normal`,
  `custom_overlay`, `custom_soft`, `custom_lighten`, `custom_screen`,
  `dark_normal`, `dark_multiply`, `dark_overlay`, `dark_soft`.
- HSV component modes: `hue`, `saturation`, `luminosity`, `color` (hue and
  saturation from the layer, brightness = max of both), `hue_mix` and
  `color_mix` (average the hue/saturation of base and layer), and `color_ave`.

To experiment, copy `config.yaml` to something like `config_test.yaml`, change
the `name`, and run:

```sh
python3 CreateLayeredImage.py --config=config_test.yaml NGC7320
```

## How colour is assigned

`FilterUtils.py` holds a table (`jwst_filters`) with the wavelength range and
a display colour for each JWST filter. Short wavelengths are blue/violet and
long wavelengths are orange/red. `FilterUtils.get_cmap_by_name(filter)` turns
a filter into a colour map that runs from black through the filter colour to a
bright highlight:

- Filters in the `nircam_filters` list use `get_nircam_colormap()`, which
  ramps to the colour from the table.
- **Every other filter**, including all MIRI filters and any NIRCam filter
  missing from that list (e.g. F300M, F335M, F360M, F470N, F480M), uses
  `get_miri_colormap()`. That function ignores the table. It takes its colour
  from matplotlib's `afmhot` map, based on the filter's wavelength position.

---

## Batch processing

- `process_subdirs.sh -a|-n|-c|-b|-f`: runs the chosen steps (align, nircam,
  composite, background, full) on every subdirectory whose name does not start
  with `_`. Note that the steps always run in the order n, c, b, f, a, whatever
  order you give the flags in. If you need alignment first, run `-a` on its own
  before the other steps.
- `genall.sh`: older batch script with a hard-coded list of targets. It does
  not generate configs.

## Other files

| File | Purpose |
|------|---------|
| `FitsUtils.py` | FITS reading, filename/filter parsing, image loading, segmentation masks, NIRCam composite. |
| `ImageUtils.py` | Assorted array helpers: normalisation, stretches, masking, saving, an older blend implementation, PSD export. |
| `LayerUtils.py` | The blend modes used by `CreateLayeredImage.py`. |
| `FilterUtils.py` | Filter table and colour maps. |
| `CheckRanges.py` | Prints the dynamic range of each `i2d` file. Useful when tuning stretches. |
| `ViewI2d.py`, `TryColorMaps.py`, `PlotColormaps.py` | Quick visual checks of a file or of the colour maps. |
| `CreatePSD.py`, `CreatePSD2.py` | Combine per-filter PNGs into a layered Photoshop file for manual editing. |
| `BlendLayers.py`, `CreateMaskedNircam.py`, `CombineFilters.py`, `NIRCamComposite.py`, `ProcessNIRCamImages.py` | Earlier experiments that the current pipeline does not use. |
| `Test*.py` | Ad hoc experiment scripts, not automated tests. |
