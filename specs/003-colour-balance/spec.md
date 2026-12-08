# Feature Specification: Balanced Colour and MIRI Overlay

**Feature**: 003-colour-balance | **Created**: 2026-12-08 | **Status**: Implemented, in review
**Input**: Owner review of 002 renders — "the highlights look a little blown out", "the colours
don't look quite right", "the NIRCam background is all blue … we are missing out on some colour
detail"; prototype choices on NGC7320, CassiopeiaA and NGC628 (variants G, T/U, X).

## Problem

1. **Cyan cast, little colour detail.** The rank palette spreads all of a target's filters from
   blue to red, so NIRCam gets only blue → cyan; and the sum of evenly spread hues is not neutral
   but cyan-green. Colour differences between filters are small next to that cast.
2. **Flat highlights.** The white point is set on the channel mean, but a saturated colour's
   brightest channel is 2–3× its mean: 2–6 % of pixels reach 255 in one channel and lose
   gradation (the clipped-white metric of 002 counted only pure white and missed this).
3. **Composite colour.** Mixing all filters' colour into the background made the composite cyan
   too; MIRI sky levels tinted whole tile footprints; separate groups of same-filter tiles that
   do not overlap kept different sky levels (a red block in NGC7320).

## User Scenarios

### US1 (P1): A colourful, natural background
The owner runs a target and `background.png` shows NIRCam colour detail: neutral typical
emission, red distant galaxies, bluer young stars, without a colour cast.

**Acceptance**: NGC7320, CassiopeiaA and NGC628 backgrounds accepted by the owner.

### US2 (P1): MIRI detail on top
`composite.png` keeps the background's brightness and colours and adds MIRI emission (dust,
ejecta) in warm colours, only where MIRI has signal; no tile footprints or abrupt edges.

**Acceptance**: the three targets accepted by the owner; luminance of the composite equals the
background's (as SC-001 of 002).

### US3 (P2): Highlights with gradation
Bright cores and stars keep gradation and go neutral rather than flat or tinted (no pink cores).

## Functional Requirements

- **FR-001** The background MUST use its own palette: the background filters over the full
  blue → red scale.
- **FR-002** The background MUST be white-balanced (one factor per channel so the channels'
  95th-percentile levels are equal) and then saturated by `saturation` (default 1.6), the gain
  fading to 1 between luminance 0.3 and 1.0 (white) and limited per pixel so no channel clips.
- **FR-003** The composite MUST be (B + M)·L_B/L_(B+M): background brightness, colour of the
  background plus MIRI emission M. In bright cores the colour MUST give way to the background's
  own colour, fading from L_B 0.3 to 1.0 (white = 1), so compact MIRI sources do not show as
  orange spots on white cores (owner review of NGC7320).
- **FR-004** M MUST contain, per MIRI filter, only the signal above its sigma-clipped sky level,
  faded in from 0.5× to 1.5× of `miri_threshold` (default 3) noise sigmas, in the overlay palette
  (yellow → red by wavelength), scaled so its 95th-percentile luminance matches the background's
  where both have data, times `miri_strength` (default 1.5; 0 = composite equals background).
- **FR-005** Both images MUST be stretched by each pixel's brightest channel (`drive="max"`),
  default `soft` 0.08, so only (100 − white_percentile) % of pixels reach 255 in any channel.
- **FR-005a** Before the display stretch, bright regions MUST be compressed at large scale
  while keeping fine structure: G = luminance blurred by 128 px; above G = 0.2 every channel
  is scaled by (G/0.2)^(p−1), p = `stretch: highlights` (default 0.5, 1 = off). The default
  white percentile is 99.8 and soft 0.04 (re-tuned after FR-009).
- **FR-005b** `luminance: short` MUST take the brightness of both images from the background
  filters up to 2.5 µm (falling back to all background filters if there are none), keeping
  each pixel's colour; the default is `all` (CassiopeiaA lost its diffuse nebula with `short`).
- **FR-006** Merge MUST put separate groups of same-filter tiles (no overlap between groups) on
  one sky level (5th percentile of the lowest file in each group).
- **FR-007** Settings `colour_strength` and `colour_signal` are replaced by `saturation`,
  `miri_strength` and `miri_threshold`; the old keys are rejected with a message naming the
  replacement.
- **FR-008** `jwstcomp filters TARGET` shows which palette (background or overlay) each filter is
  in and its colour.

## Success Criteria

- **SC-001** Composite luminance equals background luminance (|ΔL| ≤ 2 % of full scale on ≥ 99 %
  of pixels).
- **SC-002** ≤ 1 % of pixels have any channel at 255 in either image (white percentile 99.8).
- **SC-003** Owner accepts NGC7320, CassiopeiaA and NGC628 before other targets are re-run.

## Assumptions

- NIRCam is the background whenever present; targets without NIRCam have no overlay.
- Defaults are a compromise between the owner's per-target preferences (NGC628 preferred MIRI
  gain 1, the others 2); per-target tuning is in `jwstcomp.yaml`.
- **FR-009** Align MUST NOT clip values above each filter's 99.5th percentile (it maps it to 1
  and keeps brighter values); enclosed saturated holes are filled with the brightest value on
  their rim (at least 1). Owner review: every galaxy core was a flat plateau at 1.
