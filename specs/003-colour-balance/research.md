# Research: Balanced Colour and MIRI Overlay

Prototypes: NGC7320 / CassiopeiaA / NGC628 previews (factor 4), variants A–X, 2026-12-08.

## R1. White balance
**Decision**: scale channels so their 95th-percentile levels (inside the footprint) are equal.
**Why**: variant C (full NIRCam palette, unbalanced) summed to pale yellow-white with little
colour; G (balanced) gave neutral emission with clear filter-ratio colour (owner: "by far the
best version"). Percentile 95 is dominated by the emission, not the sky.
**Alternatives**: grey-world mean (sky-dominated); balancing on stars (no star catalogue).

## R2. Saturation with highlight fade
**Decision**: chroma gain 1.6, fading to 1 from luminance 0.3 to 1.0; limited per pixel so the
lowest channel reaches at most 0.
**Why**: 2.0 (G/T) over-blued stars in CassiopeiaA and tinted saturated cores pink; X (1.6 + fade)
fixed both. Limiting instead of clipping keeps hue and luminance exact (Principle I).

## R3. MIRI as warm overlay, LRGB on the background
**Decision**: composite = (B + M)·L_B/L_(B+M) with M in yellow → red (hue span 0.72–1.0).
**Why**: mixing all filters into one rank palette made the composite cyan (variants A–H);
adding MIRI to the balanced background keeps the background's colour detail where MIRI is
faint and shows dust/ejecta warm where it is strong (I–X). Brightness stays the background's.
Wavelength order is kept within each palette; across palettes MIRI is "warm by role" —
constitution 2.0.0.

## R4. MIRI sky and threshold
**Decision**: per filter, sigma-clipped (2.5σ) median sky and std; contribution
max(v − sky, 0)·smoothstep over [0.5, 1.5]·n·σ, n = 3.
**Why**: subtracting a sky percentile from the summed MIRI image left footprints of filter
subsets (L/M); per-filter percentiles depended on how much of the field is galaxy (O–Q);
sigma-clipped sky + 3σ (T) was cleanest; the smooth ramp removed abrupt onsets (owner comment).
MIRI is matched to the background at the 95th percentile of luminance, then × 1.5.

## R5. Brightest-channel stretch
**Decision**: the asinh curve runs on max(R, G, B); soft 0.08.
**Why**: saturated pixels 2.2 % → 0.7 % (NGC7320); soft 0.08 restores midtone brightness lost by
the higher white point and gives smoother transitions than 0.05 (owner comment on V).

## R6. Separate tile groups in merge
**Decision**: after the overlap spanning tree, each unreached group is shifted so its lowest file's
5th percentile equals the reference file's, then extended through its own overlaps.
**Why**: NGC7320 F1130W tiles o004/o005 (0.77) overlap no other F1130W tile (0.13–0.26) and
showed as a red block.

## R7. Core fade in the composite (owner review, NGC7320)
**Decision**: the composite colour returns to the background's as L_B rises 0.3 → 1.0 (the same
range as the background's saturation fade).
**Why**: NGC7319/NGC7318 nuclei showed saturated orange MIRI spots on white NIRCam cores
("orange on white"). Variants: fade 0.3–1.0 (neutral cores), 0.5–2.0 and 1–4 (little effect:
the spots sit below L_B 0.5), 0.3–1.0 keeping 30 % MIRI (peach cores). White percentile 99.95
made no visible difference.

## R8. Highlight compression (owner review: flat cores; STScI/Hubble comparison)
**Decision**: large-scale (Gaussian σ 128 px) luminance G above knee 0.2 scaled by
(G/0.2)^(p−1), p = 0.5; display white percentile 99.95; the composite's core fade uses the
brightness before compression.
**Why**: published images keep core gradation (PixInsight HDRMultiscaleTransform-style). The
white point is recomputed after compression, so compression alone left cores white: with
99.95 only star centres (0.02–0.06 %) reach 255. Log compression (p → 0) flattened NGC628's
smooth core into a grey disc; p = 0.3/0.5/0.7 compared on NGC7320 and NGC628, 0.5 balances
NGC7320 core detail against NGC628's natural falloff. The fade had to use pre-compression
brightness, or compressed cores re-acquired MIRI orange.

## R9. Unclipped align; short-wavelength luminance (owner review: background highlights)
**Finding**: the aligned layers clipped each filter at its 99.5th percentile, so all four
NGC7320 galaxy cores were flat at 1 (source F200W varies 22 → 188 → 34 across NGC7318a). No
later step could restore that, which is why compression and white point only made cores
cream. **Decision**: keep values above 1 in align (fingerprint `high=open`; all targets
re-align); fill saturated holes from their rim. Stretch re-tuned on the unclipped data:
white 99.8 / soft 0.04 (0.08 left CassiopeiaA's nebula dark; white 99.5 lifted NGC7320's sky
striping). **Luminance**: `short` compared with `all` on all three targets: CassiopeiaA
(F162M only) lost its diffuse nebula and showed tile blocks; NGC628 (F200W only) gained a blue
footprint edge; NGC7320 differed little. Default `all`; `short` is a per-target option.
