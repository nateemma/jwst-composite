# JWST Composite Image Pipeline

`jwstcomp` turns calibrated JWST imaging (NIRCam and MIRI) into colour composite images.
It puts every filter on one shared sky grid and colours each filter by its wavelength.
Then it layers the filters into a final picture, following a config file you can edit.

Each target lives in its own directory (`NGC628/`, `M16/`, …). That directory holds the
downloaded FITS files, the intermediates the pipeline writes, your layer configs and the
output images.

---

## Install

Python 3.11 or newer. From the repository root:

```sh
uv venv && source .venv/bin/activate      # or: python -m venv .venv
uv pip install -e '.[dev]'                # or: pip install -e '.[dev]'
```

This installs the `jwstcomp` command. Its dependencies are numpy, scipy, astropy,
reproject, pyyaml and pillow.

## Get data

Download Level-3 imaging products for your target from [MAST](https://mast.stsci.edu/)
into a directory named after the target. Keep the original MAST file names.

| File | What it is | Needed? |
|------|------------|---------|
| `jw…_<instrument>_<filter>_i2d.fits` | Calibrated, resampled science image | Yes |
| `jw…_<instrument>_<filter>_segm.fits` | Source segmentation map | Only for `mask: true` layers |
| `jw…_cat.ecsv` | Source catalogue | Not used |

The filter and instrument are read from each file's FITS header, with the file name as a
fallback. This handles NIRCam pupil-wheel filters correctly: `f150w2-f162m` is F162M and
`f444w-f470n` is F470N.

NIRCam usually covers the whole field of view. MIRI usually covers smaller areas, adding
detail in dense regions. The default configs use this: a NIRCam composite forms the
background, and masked MIRI detail goes on top.

---

## Run

```sh
jwstcomp run NGC628                     # all steps for one target
jwstcomp run --all                      # every target directory under the current one
jwstcomp run NGC628 --steps compose     # only re-render (after editing a config)
jwstcomp run NGC628 --preview 8         # fast low-resolution preview → *_preview.png
jwstcomp run NGC628 --config config.yaml  # one config (plus the composites it uses)
jwstcomp check --all                    # validate configs, show what is out of date
jwstcomp filters                        # print the filter table
jwstcomp filters NGC628                 # the colours NGC628's filters get
```

`./run_pipeline.sh NGC628` still works; it calls `jwstcomp run`.

Options for `run`:

| Option | Meaning |
|--------|---------|
| `--steps align,configs,compose` | Run only these steps. The default is all three. |
| `--config NAME` | Compose only this config (file name or output name), plus anything it depends on. Repeatable. |
| `--force` | Redo steps even if up to date. With `configs`, also overwrite generated configs. |
| `--preview N` | Compose from layers shrunk by a factor N, for fast iteration. Writes `<name>_preview.png`. The shrunk layers are cached in `aligned/preview<N>/`, so only the first preview is slow. |
| `-j N`, `--jobs N` | Exposures to align, or configs to compose, at once. Default: as many as CPU cores and memory allow. |
| `-v` / `-q` | More or less output. |

Every config for every target is checked **before** any slow work starts. If there is a
mistake (an unknown blend mode, a typo in a key, a missing file), the run stops within
seconds and nothing is written. The error names the file, the layer, the bad value and the
valid choices.

Steps skip themselves when their outputs are up to date. Re-running an unchanged target
does nothing. After you edit a config, only that composite and any composites that use it
are re-rendered; alignment is never repeated.

### What the steps do

```
 *_i2d.fits, *_segm.fits
        │
        ├──▶ configs   write any missing config*.yaml (never overwrites yours)
        │              (runs first: cheap, and every config is validated up front)
        ├──▶ align     → aligned/<stem>.fits       (slow, once per target)
        │
        └──▶ compose   → <name>.png for every config
                         → composites/<name>.fits    (when another config uses it)
```

1. **configs** writes default configs that don't exist yet: `config_nircam.yaml`,
   `config_composite.yaml`, `config_background.yaml` and `config.yaml`. Files you already
   have are left alone.
2. **align** finds one sky grid that covers every exposure, at the finest pixel scale among
   them. It then reprojects each exposure onto that grid. Each filter is scaled linearly so
   its 0.5th–99.5th percentile range maps to 0–1. Small enclosed NaN holes (saturated star
   cores) become white. Segmentation maps become simple yes/no masks with softened edges.
   Output: one losslessly compressed float32 FITS file per exposure in `aligned/`. Each
   holds only the part of the mosaic its exposure covers, with its own WCS and its position
   in the mosaic (`ORIGINY`/`ORIGINX`), so you can open them in DS9. Exposures are aligned in
   parallel.
3. **compose** renders every config in dependency order. For example, `nircam` comes
   before `background`, which comes before the final image. PNGs are written with north up
   and east left.

---

## How colour works

- **Colour encodes wavelength.** By default (`palette: rank`) the filters present in a target
  are ordered by wavelength and spread evenly from blue (shortest) through cyan, green and
  yellow to red (longest). Every filter gets a distinct, vivid colour, whichever instruments
  and filters the target has. `jwstcomp filters NGC628` shows the result:

  ```
  F200W blue · F300M sky blue · F335M cyan · F360M sea green · F560W green ·
  F770W yellow-green · F1000W yellow · F1130W orange · F2100W red
  ```

  A filter's colour therefore depends on which other filters the target has. To use fixed
  colours instead, set `palette: table` in a config: these are the hand-picked colours in the
  filter table (`jwstcomp filters`, defined in `src/jwstcomp/filters.py`).
- A filter's layer is `brightness × filter colour`. Faint emission is dim, but it keeps the
  filter's hue and saturation. It never shifts toward brown.
- Layers are combined before any stretching, using the blend mode for each layer.
- At the end, **one** asinh stretch brightens faint detail. It multiplies the three colour
  channels of each pixel by the same factor, so colours are kept exactly.

### Cropping

The mosaic covers every exposure, and a wide MIRI product can make it much larger than the
NIRCam field. In NGC628, one MIRI mosaic spans 97% of the grid while NIRCam covers 22%. By
default (`crop: nircam`) each config renders only the area covered by NIRCam data. Other
choices: `crop: data` covers all exposures, and `crop: none` covers the whole mosaic. Configs
with different crops can use each other's output; images are placed by sky position.

Stretch settings can be changed per config (see below). Smaller `soft` values give a
stronger stretch and brighter faint detail. `black_percentile` sets how much of the
faintest background is pushed to black; raise it if the sky looks noisy.

---

## Layer configs

```yaml
name: NGC628_full_01          # output: NGC628/NGC628_full_01.png
default_blend: screen         # used by layers without `blend` (default: add)
palette: rank                 # optional: rank (default) or table
crop: nircam                  # optional: nircam (default), data or none
stretch:                      # optional
  soft: 0.1                   # asinh softening; smaller = brighter faint detail
  white_percentile: 99.8      # brightness percentile mapped to white
  black_percentile: 10        # brightness percentile mapped to black (hides sky noise)
layers:
- file: background.png        # another config's output (here: name "background")
  blend: normal
- file: jw02107-o039_t018_miri_f1130w_img.png   # an exposure
  mask: true                  # only where the segmentation map has sources
  opacity: 0.5
  # colour: F444W             # optional: another filter's colour (from this target's palette),
  #                           #   [r, g, b], or "background"
  # gate: true                # only blend where both base and layer are reasonably bright
```

| Key | Default | Meaning |
|-----|---------|---------|
| `file` | required | An exposure (`<stem>`, `<stem>_img.png` or `<stem>_i2d.fits`), or another config's output (`<name>` or `<name>.png`). |
| `color` | `true` for exposures | Colour the layer. If `false`, the exposure is used in white. |
| `colour` | filter colour | Override the colour: a filter name (its colour in this target's palette), `[r, g, b]` (each 0–1), `background` or `custom_cool`. For another config's output, this recolours it by its brightness. |
| `mask` | `false` | Multiply by the segmentation mask. |
| `opacity` | `1.0` | 0–1. |
| `blend` | `default_blend` | One of the modes below. |
| `gate` | `false` | Blend only where both the base and the layer are brighter than `gate_threshold` (default 0.13). |

**Blend modes:**
- `add` sums light. This is the default for building composites.
- `screen` adds colour without ever darkening. Use it for overlays.
- `normal` covers the base.
- `lighten`, `darken`, `multiply`, `overlay`, `soft_light` and `subtract` work as in image
  editors.

### Old configs

Configs written for the old scripts keep working without edits. `jwstcomp check` lists
what was translated:

| Old | Now |
|-----|-----|
| `color`, `color_mix`, `color_ave`, `hue`, `hue_mix`, `saturation` | `screen` |
| `custom_normal`, `custom_overlay`, `custom_soft`, `custom_lighten`, `custom_screen`, `dark_*` | the matching mode with `gate: true` |
| `luminosity` | `normal` |
| `mask_blacks` | `gate` |
| `map` | `colour` (matplotlib colour map names such as `afmhot` fall back to the filter colour) |
| `nircam.png`, `background.png`, `composite.png` | the outputs of the configs with those names |

The old hue-mixing modes are the ones that produced muddy brown and grey, so configs that
use them now look different, and more colourful. Old renders were also rotated 180°
relative to the standard north-up orientation used now, used the table colours (add
`palette: table` to get those back), and were not cropped (add `crop: none`).

---

## Moving from the old scripts

| Old | New |
|-----|-----|
| `run_pipeline.sh <dir>` | `jwstcomp run <dir>` (the script still works) |
| `CreateAlignedImages.py` | `jwstcomp run <dir> --steps align` |
| `CreateConfigFiles.py` | `jwstcomp run <dir> --steps configs` (no longer overwrites) |
| `CreateNircamComposite.py`, `CreateFullComposite.py` | the generated `config_nircam.yaml` and `config_composite.yaml` |
| `CreateLayeredImage.py --config=X <dir>` | `jwstcomp run <dir> --steps compose --config X` |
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

The colour report measures how much of an image is muddy "brown" (dim warm tones), and
writes a downscaled before/after comparison.

| Path | Contents |
|------|----------|
| `src/jwstcomp/` | The library and CLI: `filters`, `fitsio`, `stretch`, `colour`, `masks`, `blend`, `layers`, `align`, `config`, `compose`, `pipeline`, `cli`. |
| `tests/` | `unit/` for the image maths; `integration/` for whole-pipeline runs on synthetic data and for loading every real config. |
| `tools/` | Developer utilities: `colour_report.py`, and `import_legacy_pngs.py` (builds approximate `aligned/` layers from the old 8-bit `*_img.png` files, for trying the compose step without re-aligning). |
| `experiments/legacy/` | The previous scripts, for comparison. |
| `specs/` | Spec Kit design documents (spec, plan, research, tasks). |
| `.specify/memory/constitution.md` | Project principles. |
