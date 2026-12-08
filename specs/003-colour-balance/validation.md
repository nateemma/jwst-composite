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
