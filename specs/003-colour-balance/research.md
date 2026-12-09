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

## R10. Core fade on half-compressed brightness (owner review, NGC1566 central disc)
**Decision**: the composite's core fade sees L_B / compression^0.5 (`lrgb.FADE_COMPRESSION`),
range still 0.3–1.0 (RENDER_VERSION 6).
**Why**: measured before compression (R8), NGC1566's whole bulge counted as a core, so the MIRI
colour vanished over a wide flat blue-white disc with a hard edge against the orange disc; NGC628
showed a smaller white blob. Measured after compression, both looked natural but NGC7318's
nuclei turned saturated yellow (stellar F560W/F770W light). Compared on NGC1566, NGC7320 and
NGC628: power 1 (before), 0.5 and 0.7 with 0.3–1.0, 0.5 with 0.5–1.5, 0 with 0.3–1.0 and
0.5–1.0. Power 0.5 with 0.3–1.0 gave warm, structured galaxy cores with a small white nucleus
and kept NGC7318's nuclei white.
**Not fixed**: NGC1566's nucleus shows a blue dot in an orange ring ~20 px across: F300M–F360M
are saturated there and their filled holes are flat plateaus (~5) while F200W peaks at 140.

## R11. Paler background palette (owner review: NGC3132 central star blue, NGC7320 field galaxies red)
**Decision**: the NIRCam (background) rank palette uses HSV saturation 0.6
(`palette.BACKGROUND_SATURATION`); the MIRI overlay palette keeps 0.85 (RENDER_VERSION 7).
**Why**: with 0.85 each NIRCam filter was close to a pure hue, so modest spectral slopes became
strong colours: NGC3132's hot central star and its spikes were deep blue, redshifted field
galaxies in NGC7320 saturated orange-red. Lowering `saturation` (1.6 → 0.8) barely changed
them: it fades out in highlights, and the colour comes from the channel ratios the palette
sets. Palette saturation 0.85 / 0.6 / 0.45 / 0.3 compared on NGC3132 and NGC7320; then
background-only 0.85 / 0.6 / 0.45 on NGC3132, NGC7320, NGC628, CassiopeiaA and
TarantulaNebula. 0.6 gives near-white stars and soft orange galaxies while nebulae keep their
colour; 0.45 drained CassiopeiaA's green nebula. Lowering the MIRI palette too washed out
NGC3132's nebula. Each palette still has one fixed saturation (Constitution Principle I).

## R12. Multi-scale highlight compression; star-referenced white balance tried (owner review)
**Decision**: after the σ 128 px pass (knee 0.2), highlight compression runs again at σ 32 and
8 px with knee 0.3 (`lrgb.HIGHLIGHT_DETAIL_SCALES`, `HIGHLIGHT_DETAIL_KNEE`; RENDER_VERSION 8).
**Why**: NGC1566's nucleus stayed a flat white disc ~100 px in radius at full resolution: its
profile rises from 0.6 to 19 (display white 0.59, 2–30× white) inside the σ 128 blur, which
barely lowers it. A display shoulder (fixed tanh above 0.7–0.9, or adaptive up to the
99.999th percentile) only greyed the disc. A second pass at σ 16 (knee 0.5/1.0) or σ 32
(knee 0.5) did little; σ 32 + 8 with knee 0.3 shrank the disc to the nucleus, gave the
Cartwheel core its inner ring and left CassiopeiaA's stars unchanged (a star blurred by σ 8
stays far below the knee). σ 64/16/4 looked the same and costs more.
**Star white balance (not adopted)**: channels scaled so the 50 brightest unsaturated compact
sources (rank 5–55) are neutral. Fainter compact sources are mostly red distant galaxies
(NGC7320 chroma b−r −0.10 for ranks 300–3000 vs +0.18 for the top 10), so only the brightest
are stars, and they are much bluer than the emission the percentile balance neutralises. Result:
NGC3132's central star a little less blue but still violet (a hot white dwarf), its sky olive;
NGC7320 field galaxies warmer; NGC628 unchanged; CassiopeiaA strongly green.

## R13. Neutral saturated cores (owner review: NGC1566 nucleus, NGC3132 central star)
**Decision**: compose marks each background layer's saturated-hole plateaus (3×3 range ≤ 1e-4
of the value, value ≥ 0.9: align fills a saturated hole with one constant, so its interior is
exactly flat) and, after the white balance, moves each region (≥ 4 px, grown by its own
equivalent radius, feathered over 3 px) to its channel mean (RENDER_VERSION 9).
**Why**: filters saturate over different radii, so one filter's flat fill sits against
another's real peak: NGC1566's nucleus showed a blue dot (F200W peak 140 vs F300M–F360M
plateaus ~5) in an orange ring, and bright stars had blue core dots (NGC7320). Detection on
merged layers found only star and nucleus cores (NGC1566 F300M 6 regions, NGC3132 F090W 3,
NGC7320 F444W 28), with no re-align needed. Both artefacts became neutral white cores.
**NGC3132**: with neutral cores its central star is white; its spikes stayed blue (the star
dominates F090W). `filter_weight: {F090W: 0.6}` softens them to lilac; 0.4 turned them pinkish.
The neutral zone fades out smoothly (smoothstep) over 2 equivalent radii + 6 px: a fixed 3 px
edge left M16's brightest star (a large saturated core) inside a hard-edged grey disc.

## R14. Fill only saturated holes (owner review: M16 red/green MIRI patch)
**Finding**: align filled every enclosed NaN region ≤ 10 000 px with max(rim, clip high). A
masked MIRI region in M16 (F770W, F1130W; rim ~0.03–0.1) became a flat patch at 1.0 → a red
and green block in the overlay. The same rule turned thousands of single bad pixels into
white-level dots (M16 F770W: 4 092 holes, Tarantula F335M: 7 108, against 36 and 126
saturated cores). **Decision**: a hole is a saturated core only if its rim median exceeds the
ring at 1–2 hole radii by max(|ring median|, 5 σ_MAD); those are filled as before. Other
holes ≤ 50 px (bad pixels) get their rim median; larger ones (masked regions) stay NaN.
Align fingerprint changed (`rim5,bad50`): all targets re-aligned.
