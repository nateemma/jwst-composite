# Contract: Target settings (`<target>/jwstcomp.yaml`, optional) — revision 003

As specs/002-lrgb-tile-merge/contracts/settings.md, except:

```yaml
saturation: 1.6        # optional, 0–3: background colour saturation (1 = none; fades in highlights)
miri_strength: 1.5     # optional, 0–5: how strongly MIRI emission colours the composite (0 = off)
miri_threshold: 3      # optional, 0–10: MIRI signal must exceed its sky by this many noise sigmas
stretch:
  soft: 0.08           # default changed from 0.1
```

`colour_strength` and `colour_signal` are no longer accepted; the error names the replacement.

## What the pipeline makes

1. One merged layer per filter.
2. `background.png`: NIRCam filters in the background palette (blue → red), white-balanced and
   saturated.
3. `composite.png`: brightness of the background; colour of background + MIRI emission above
   its sky in the overlay palette (yellow → red). Without MIRI the composite equals the
   background.
