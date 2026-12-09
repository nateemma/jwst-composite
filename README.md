# JWST Composite Image Pipeline

`jwstcomp` turns calibrated JWST imaging (NIRCam and MIRI) into colour composite images.
It puts every filter on one shared sky grid, combines the files of each filter, and makes
two images per target with no configuration:

- `background.png`: the NIRCam filters combined, each in its wavelength colour, white-balanced;
- `composite.png`: the background with MIRI emission added in warm colours wherever MIRI has
  signal, at the background's brightness.

Each target lives in its own directory (`NGC628/`, `M16/`, …). That directory holds the
downloaded FITS files, the intermediates the pipeline writes, an optional settings file and
the output images.

---

## Install

Python 3.11 or newer. From the repository root:

```sh
uv venv && source .venv/bin/activate      # or: python -m venv .venv
uv pip install -e '.[dev]'                # or: pip install -e '.[dev]'
```

This installs the `jwstcomp` command. Its dependencies are numpy, scipy, astropy,
reproject, pysiaf, pyyaml and pillow.

## Get data

Download Level-3 imaging products (`jw…_<instrument>_<filter>_i2d.fits`) for your target
from [MAST](https://mast.stsci.edu/) into a directory named after the target. Keep the
original MAST file names. Other products (`_segm.fits`, `_cat.ecsv`) are not used.

The filter and instrument are read from each file's FITS header, with the file name as a
fallback. This handles NIRCam pupil-wheel filters correctly: `f150w2-f162m` is F162M and
`f444w-f470n` is F470N.

NIRCam usually covers the whole field of view in one file per filter. MIRI often comes as
several smaller tiles per filter (CassiopeiaA has 43 MIRI files for 9 filters); the pipeline
combines them.

---

## Run

```sh
jwstcomp run NGC628                     # all steps for one target
jwstcomp run --all                      # every target directory under the current one
jwstcomp run NGC628 --preview 8         # fast low-resolution preview → *_preview.png
jwstcomp run NGC628 --steps compose     # only re-render (after editing jwstcomp.yaml)
jwstcomp check --all                    # validate settings, show what is out of date
jwstcomp filters                        # print the filter table
jwstcomp filters NGC628                 # the colours NGC628's filters get
```

`./run_pipeline.sh NGC628` still works; it calls `jwstcomp run`.

Options for `run`:

| Option | Meaning |
|--------|---------|
| `--steps align,merge,compose` | Run only these steps. The default is all three. A step whose inputs are out of date (merge after a re-align, compose after a re-merge) is skipped with a message instead of running on stale files: include the earlier step. |
| `--force` | Redo steps even if up to date. |
| `--preview N` | Merge and compose from layers shrunk by a factor N, for fast iteration. Writes `background_preview.png` and `composite_preview.png`. Shrunk layers are cached, so only the first preview is slow. |
| `-j N`, `--jobs N` | Exposures to align, or filters to merge, at once. Default: as many as CPU cores and memory allow. |
| `-v` / `-q` | More or less output. |

Settings for every target are checked **before** any slow work starts. If there is a
mistake (a typo in a key, an unknown file or filter), the run stops within seconds and
nothing is written.

Steps skip themselves when their outputs are up to date. Re-running an unchanged target
does nothing. After you edit `jwstcomp.yaml`, only what it affects is redone: the images,
plus the merged layer of a filter whose exclusions changed. Alignment is never repeated.

### What the steps do

```
 *_i2d.fits
     │
     ├──▶ align     → aligned/<stem>.fits            (slow, once per target)
     ├──▶ merge     → aligned/merged/<FILTER>.fits   (one layer per filter)
     └──▶ compose   → background.png, composite.png
                      composites/background.fits, composites/composite.fits (linear)
```

1. **align** finds one sky grid that covers every exposure, at the finest pixel scale among
   them, and reprojects each exposure onto it. Each filter is scaled linearly so its
   0.5th–99.5th percentile range maps to 0–1 (one range shared by all files of the filter).
   Small enclosed NaN holes (saturated star cores) become white. MIRI coronagraph windows,
   which some products include next to the imager field, are removed. Output: one
   losslessly compressed float32 FITS file per exposure, holding only the part of the
   mosaic it covers, with its own WCS (open them in DS9). Exposures are aligned in parallel.
2. **merge** combines all files of each filter into one layer. Files from different
   programmes often sit on different background levels, so each file is first shifted to
   match the files it overlaps. Where files overlap the result is a weighted average, never
   a sum: deeper exposures (longer `EFFEXPTM`) count
   more, and each file's weight fades over 64 pixels towards its edge so small background
   differences between tiles do not show as seams.
3. **compose** makes the two images (see below). PNGs are written with north up and east
   left.

---

## How colour works

- **Colour encodes wavelength**, in two palettes. By default (`palette: rank`) the background
  filters (NIRCam) are ordered by wavelength and spread evenly from blue (shortest) through
  cyan, green and yellow to red (longest). The MIRI filters are spread the same way over the
  warm end only, yellow to red, so mid-infrared emission (dust, hot gas) always reads as warm
  on top of the NIRCam colours. The NIRCam colours are paler than the MIRI ones, so hot stars
  stay near white and distant galaxies a soft orange rather than deep blue and red.
  `jwstcomp filters NGC628` shows each filter's palette and colour.

  A filter's colour therefore depends on which other filters the target has. To use fixed
  colours instead, set `palette: table` in `jwstcomp.yaml`: these are the hand-picked colours
  in the filter table (`jwstcomp filters`, defined in `src/jwstcomp/filters.py`).
- A filter's layer is `brightness × filter colour`. Faint emission is dim, but it keeps the
  filter's hue. It never shifts toward brown.
- **Background**: the NIRCam filters are added together, each in its colour, before any
  stretching. (A target with no NIRCam data uses all its filters.) The sum is then
  white-balanced: each colour channel is scaled so that typical emission comes out neutral,
  instead of taking a cast from the palette. What remains is real colour: how each part of the
  image differs between filters (red distant galaxies, bluer young stars). Finally the colours
  are made more vivid (`saturation`, default 1.6), less so towards the highlights, so bright
  cores stay neutral instead of tinted. Saturated star and galaxy cores (where the detector filled in
  a flat value, at different sizes in different filters) are made neutral white, so they show
  no coloured dot or ring.
- **Composite** (luminance + colour, as in astrophotography "LRGB"): the brightness of every
  pixel is the background's. The colour is that of the background plus the MIRI emission.
  For each MIRI filter, only its signal clearly above its own sky (`miri_threshold`, default
  3 noise sigmas, faded in gradually) counts, so tile edges and sky noise add no colour. Where
  MIRI is faint the composite looks like the background; where it is strong, it turns warm.
- At the end, **one** asinh stretch per image brightens faint detail. It multiplies the three
  colour channels of each pixel by the same factor, so colours are kept exactly. The curve is
  driven by each pixel's brightest channel, so only the brightest 0.2 % of pixels reach full
  brightness in any channel: vivid highlights keep their gradation instead of going flat.
  Before that, the large-scale brightness of bright regions (galaxy and nebula cores) is
  compressed while their fine structure is kept (`stretch: highlights`), so cores show detail
  instead of a white blob, and in the composite their colour stays the background's.

### Cropping

The mosaic covers every exposure, and a wide MIRI product can make it much larger than the
NIRCam field. In NGC628, one MIRI mosaic spans 97% of the grid while NIRCam covers 22%. By
default (`crop: nircam`) only the area covered by NIRCam data is rendered. Other choices:
`crop: data` covers all exposures, and `crop: none` covers the whole mosaic.

---

## Settings (`jwstcomp.yaml`, optional)

Most targets need no settings. To fix a bad file or tune a target, create
`<target>/jwstcomp.yaml`; every key is optional:

```yaml
exclude:                          # files (stem, with or without _i2d.fits) or whole filters
- jw01947-o003_t011_miri_f1130w
- F2550W
filter_weight:                    # scale a filter in both images (0–5, default 1)
  F770W: 0.5
saturation: 1.6                   # background colour vividness (0–3; 1 = as balanced)
miri_strength: 1.5                # how strongly MIRI colours the composite (0–5; 0 = off)
miri_threshold: 3                 # MIRI must exceed its sky by this many noise sigmas (0–10)
luminance: all                    # brightness from: all (NIRCam) or short (F090W–F200W only)
stretch:
  soft: 0.04                      # asinh softening; smaller = brighter faint detail
  white_percentile: 99.8          # share of pixels below full brightness in any channel
  black_percentile: 10            # brightness percentile mapped to black (hides sky noise)
  highlights: 0.5                 # compress bright cores to keep their detail (0.1–1; 1 = off)
crop: nircam                      # nircam (default), data or none
palette: rank                     # rank (default) or table
```

Names are case-insensitive. The pipeline never writes or changes this file. The full
description is in `specs/003-colour-balance/contracts/settings.md`.

Tips: if MIRI tile edges or noise tint the composite, raise `miri_threshold`; to colour more
faint dust, lower it or raise `miri_strength`. For more natural colours, lower `saturation`.
A filter weight of 0 removes the filter from both images but keeps the other filters' colours
as they were.

### Old layer configs

Earlier versions built images from per-file layer configs (`config*.yaml`) with blend modes
and segmentation masks. Those are no longer read: the pipeline prints one warning per target
that has them and otherwise leaves them alone. Their outputs (`nircam.png`,
`<target>_full_01.png`, …) are not updated; delete them, and the configs, when you no longer
need them. Their main uses map to settings: skipping a bad file → `exclude`; making a file
contribute less → `filter_weight`.

---

## Moving from the old scripts

| Old | New |
|-----|-----|
| `run_pipeline.sh <dir>` | `jwstcomp run <dir>` (the script still works) |
| `CreateAlignedImages.py` | `jwstcomp run <dir> --steps align` |
| `CreateConfigFiles.py` | not needed: the flow is fixed (optional `jwstcomp.yaml`) |
| `CreateNircamComposite.py`, `CreateFullComposite.py`, `CreateLayeredImage.py` | `jwstcomp run <dir> --steps compose` (`background.png`, `composite.png`) |
| `process_subdirs.sh`, `genall.sh` | `jwstcomp run --all [--steps …]` |

The old `*_img.png` / `*_segm.png` intermediates are no longer used. The first `align` run
creates the new `aligned/` files. Old files are left in place; delete them when you no
longer need them. The old scripts themselves are kept, unchanged, in
`experiments/legacy/`.

---

## Development

```sh
pytest                   # unit tests + a small synthetic end-to-end target (seconds)
python tools/colour_report.py BEFORE.png AFTER.png --side-by-side cmp.png
```

### Finding more targets

`tools/find_targets.py` lists public JWST targets you do not have yet, ranked by how many
NIRCam and MIRI filters they were observed in (both instruments earn a bonus). It queries
MAST once a day (cached in `~/.cache/jwstcomp/`), groups observations by position, and drops
calibration, solar-system, blank-field, deep-survey and lensing-cluster pointings
(`--surveys` keeps them). Needs `uv pip install --python .venv "jwstcomp[tools]"`.

```sh
python tools/find_targets.py                          # top 30
python tools/find_targets.py --need-miri --kind "nebula|cluster|remnant"
python tools/find_targets.py --files 4                # i2d files and sizes of candidate 4
python tools/find_targets.py --download 4 --to Westerlund2   # then: jwstcomp run Westerlund2
```

Sizes vary a lot: a large NIRCam mosaic is ~5 GB per filter. Check with `--files` first.


The colour report measures how much of an image is muddy "brown" (dim warm tones), and
writes a downscaled before/after comparison.

| Path | Contents |
|------|----------|
| `src/jwstcomp/` | The library and CLI: `filters`, `palette`, `fitsio`, `fields`, `stretch`, `colour`, `layers`, `settings`, `align`, `merge`, `lrgb`, `compose`, `pipeline`, `cli`. |
| `tests/` | `unit/` for the image maths; `integration/` for whole-pipeline runs on a small synthetic target. |
| `tools/` | Utilities: `colour_report.py`, `find_targets.py`. |
| `experiments/lrgb_check.py` | Measures a rendered target: composite vs background brightness, dark and white pixel shares, merged-tile overlaps. |
| `experiments/legacy/` | The previous scripts, for comparison. |
| `specs/` | Spec Kit design documents (spec, plan, research, tasks). |
| `.specify/memory/constitution.md` | Project principles. |
