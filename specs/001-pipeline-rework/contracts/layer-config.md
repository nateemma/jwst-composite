# Contract: Layer config (`<target>/config*.yaml`)

> **Superseded by feature 002** (2026-12-08): per-file layer configs, the `configs` step and
> `--config` were retired. See [002 contracts](../../002-lrgb-tile-merge/contracts/).

```yaml
name: NGC628_full_01           # required; output <target>/<name>.png
default_blend: screen          # optional; default "add"
stretch:                       # optional
  soft: 0.1                    # asinh softening, > 0 (smaller = stronger stretch)
  white_percentile: 99.8       # luminance percentile mapped to white, 50–100
  black_percentile: 10         # luminance percentile mapped to black, 0–50
layers:                        # required, at least one
- file: background.png         # required (see "Sources")
  color: false                 # optional, default true for aligned layers, false for composites
  colour: F444W                # optional override (see "Colour"); legacy key: map
  mask: false                  # optional, default false; apply segmentation mask
  opacity: 1.0                 # optional, 0–1, default 1.0
  blend: normal                # optional, default = default_blend
  gate: false                  # optional, default false; legacy key: mask_blacks
  gate_threshold: 0.13         # optional, 0–1
```

Unknown keys are errors. `color` and `colour` are distinct keys: `color` is the legacy boolean
"colourise this layer"; `colour` is the colour to use.

## Sources (`file`)

Resolved in this order:

1. `<stem>_img.png` or `<stem>_i2d.fits` or `<stem>` → aligned layer `aligned/<stem>.fits`.
2. `<name>.png` or `<name>` where `<name>` is the `name` of another config in the same target →
   that composite's linear output. Generated names: `nircam`, `composite`, `background`.
3. Otherwise: error `layer N: source 'X' not found`.

## Colour

- Absent → aligned layers use their filter's table colour; composites keep their own RGB.
- Filter name (`F444W`) → that filter's colour.
- `[r, g, b]` with each 0–1 → that colour.
- `background`, `custom_cool` → built-in neutral tints.
- A matplotlib colormap name (legacy, e.g. `afmhot`) → warning, filter colour used.

## Blend modes

`add`, `screen`, `normal`, `lighten`, `darken`, `multiply`, `overlay`, `soft_light`, `subtract`.

Legacy names are accepted with a warning and mapped as in [research.md R2](../research.md#r2-blend-modes-and-legacy-names).

## Generated configs (`jwstcomp run --steps configs`)

Written only if missing.

| File | `name` | Layers |
|------|--------|--------|
| `config_nircam.yaml` | `nircam` | every NIRCam aligned layer, `add`, unmasked |
| `config_composite.yaml` | `composite` | every aligned layer, masked, `add` |
| `config_background.yaml` | `background` | `nircam` (`normal`), then each NIRCam layer masked, `opacity 0.4`, `screen` |
| `config.yaml` | `<TARGET>_full_01` | `background` (`normal`), then each MIRI layer masked, `opacity 0.5`, `screen` |
