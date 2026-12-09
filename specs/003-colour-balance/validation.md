# Validation: Balanced Colour and MIRI Overlay (2026-12-08)

Full-resolution renders with the defaults (NGC628 also with `miri_strength: 1.0` in its
`jwstcomp.yaml`). Test suite: all pass.

| | NGC7320 | CassiopeiaA | NGC628 |
|---|---|---|---|
| merge (re-run, MERGE_VERSION 3) | 50 s | 68 s | 24 s |
| compose | 125 s | 129 s | 35 s |
| SC-001 composite ΔL ≤ 2 % | 100 % (max 2.4e-7) | 100 % | 100 % |
| SC-002 pixels with a channel at 255: background / composite | 0.47 / 0.25 % | 0.16 / 0.19 % | 0.34 / 0.18 % |
| (feature 002, for comparison) | 2.1 / 1.9 % | 5.7 / 2.5 % | 3.7 / 2.0 % |

Preview (factor 4) and full-resolution MIRI sky statistics agree (NGC628 F770W: sky 0.0083 /
0.0082, noise 0.0132 both), so previews are representative for tuning.

NGC628: ~29 % of F770W pixels are above the 3σ threshold, so MIRI colours most of the disk;
`miri_strength` 1.0 changes it only slightly.

Review images: `/private/tmp/claude-501/s/351445257186/scratchpad/{NGC7320,CassiopeiaA,NGC628}_003.png`.

**Awaiting owner acceptance (SC-003).**

## Round 2 (owner review: "orange on white" cores; flat highlights)

Core fade (FR-003), highlight compression p = 0.5 and white percentile 99.95 (FR-005a).

| | NGC7320 | CassiopeiaA | NGC628 |
|---|---|---|---|
| compose | 131 s | 134 s | 36 s |
| SC-001 | 100 % | 100 % | 100 % |
| pixels with a channel at 255: background / composite | 0.04 / 0.04 % | 0.05 / 0.05 % | 0.02 / 0.02 % |

Review images: `/private/tmp/claude-501/s/351445257186/scratchpad/{NGC7320,CassiopeiaA,NGC628}_003c.png`,
`NGC7320_003c_crop.png`. Reference comparison: Hubble 2009 Stephan's Quintet and STScI 2022 MIRI
release (owner downloads); notes in research.md R8.

## Round 3 (owner review: "is the background blown out in highlights?")

Yes: align clipped every filter at its 99.5th percentile, so every galaxy core was flat at 1
(FR-009). Fixed; all three targets re-aligned. Stretch re-tuned (white 99.8, soft 0.04);
`luminance: short` added as an option (default `all`, R9); NGC7320 excludes F1500W
(`NGC7320/jwstcomp.yaml`).

| | NGC7320 | CassiopeiaA | NGC628 |
|---|---|---|---|
| align (preview run) | 144 s | 183 s | 75 s |
| merge / compose (full) | 46 s / 128 s | 61 s / 134 s | 23 s / 36 s |
| SC-001 | 100 % | 100 % | 100 % |
| pixels with a channel at 255: background / composite | 0.14 / 0.14 % | 0.10 / 0.10 % | 0.04 / 0.05 % |

Review images: `/private/tmp/claude-501/s/351445257186/scratchpad/{NGC7320,CassiopeiaA,NGC628}_003d.png`,
`NGC7320_003d_{background,composite}_crop.png`.

## Remaining targets (T013), full resolution, after acceptance

All 11 re-aligned, merged and composed without errors (about 19 min in total).

| target | align | merge | compose | channel at 255 (bg / comp) |
|---|---|---|---|---|
| ARP142 | 25 s | 9 s | 39 s | 0.11 / 0.11 % |
| Cartwheel | 26 s | 9 s | 21 s | 0.10 / 0.10 % |
| HH46 | 52 s | 21 s | 82 s | 0.02 / 0.02 % |
| M16 | 36 s | 15 s | 81 s | 0.01 / 0.01 % |
| NGC1566 | 49 s | 13 s | 29 s | 0.10 / 0.10 % |
| NGC3132 | 16 s | 5 s | 19 s | 0.09 / 0.09 % |
| NGC602 | 44 s | 15 s | 54 s | 0.02 / 0.02 % |
| Serpens | 40 s | 21 s | 76 s | 0.05 / 0.05 % |
| SpanishDancer | 60 s | 19 s | 34 s | 0.10 / 0.09 % |
| TarantulaNebula | 75 s | 26 s | 91 s | 0.01 / 0.01 % |
| WR124 | 24 s | 8 s | 21 s | 0.06 / 0.06 % |

Review sheets: `/private/tmp/claude-501/s/351445257186/scratchpad/others_{1,2}.png`.
Open points: M16 composite has a reddish MIRI tile patch at the top (like NGC7320's strip
left of NGC7317); NGC602 and HH46 backgrounds show tile/stripe structure from the data; the
spiral galaxies (NGC1566, SpanishDancer) are strongly orange, as NGC628 was before its
`miri_strength: 1.0`.

### Follow-ups (target settings)

- M16: F1500W (and faintly F1130W) has a smooth stray-light blob above the pillars, absent in
  F770W: `exclude: [F1500W]` removes the red patch.
- NGC7320: the red strip left of NGC7317 is a bright edge on one F1130W tile, and F1130W also
  tinted the NGC7318 halo yellow-green: `exclude: [F1130W, F1500W]` (STScI's composite used
  only short MIRI bands).
- NGC1566, SpanishDancer: `miri_strength: 1.0` (as NGC628). SpanishDancer stayed yellower than
  NGC1566 although it is the same galaxy: with eight MIRI filters the rank palette put the dust
  bands (F770W–F1280W) in yellow. Owner preferred NGC1566's look, so SpanishDancer now excludes
  F1280W, F1500W, F1800W and F2550W (same MIRI set as NGC1566).
- NGC1566 central disc (owner review): the bulge was a flat blue-white disc. The composite's
  core fade now sees half-compressed brightness (research R10; all targets re-rendered).
- NGC3132 central star blue, NGC7320 field galaxies orange-red (owner review): background palette
  saturation 0.85 → 0.6 (research R11; all targets re-rendered).
- NGC1566 nucleus still a flat white disc at full resolution: multi-scale highlight compression
  (research R12; all targets re-rendered). Star-referenced white balance tried and not adopted
  (R12).
- Saturated cores neutralised (NGC1566 nucleus dot and ring, blue star cores); NGC3132
  `filter_weight: {F090W: 0.6}` (research R13; all targets re-rendered).
- M16 red/green patch: a masked MIRI region filled as if saturated. Align now fills only
  holes with a bright rim and in-paints small bad pixels (research R14; all targets re-aligned).

Review sheet: `/private/tmp/claude-501/s/351445257186/scratchpad/followup_full.png`.
