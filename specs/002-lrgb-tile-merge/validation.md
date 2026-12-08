# Validation: Fixed LRGB Pipeline with Same-Filter Merging

## Baseline (T001, 2026-12-08)

- Test suite before the change: 330 passed in 23.7 s.
- "Before" images preserved as `composite_masked.png` (copies of the masked `composite.png`) in
  CassiopeiaA/, Cartwheel/ and NGC628/.

## Results (T019–T021, 2026-12-08)

Test suite: all pass (unit tests added for background offsets and seamless merging of offset
tiles). Measurements: `python experiments/lrgb_check.py <TARGET>` on full-resolution renders.

| | CassiopeiaA | Cartwheel | NGC628 |
|---|---|---|---|
| Files / filters | 46 / 12 | 14 / 13 | 14 / 9 |
| align (re-run, new format) | 192 s | 23 s | 76 s |
| merge | 75 s | 15 s | 26 s |
| compose (both images) | 175 s | 26 s | 41 s |
| SC-001 \|ΔL\| ≤ 2 % | 100 % (max 2.4e-7) | 100 % | 100 % |
| SC-002 dark share: composite / background / old masked | 28.4 / 28.4 / 86.0 % | 67.4 / 67.4 / 86.7 % | 22.2 / 22.2 / 79.9 % |
| SC-003 clipped white: composite / background | 0 / 0 % | 0 / 0 % | 0 / 0 % |
| SC-004 F770W edge step (plain sum would give) | 0.4 % (360 %) | one file | 2.2 % (2735 %) |

SC-007 (compose time): the old flow composed four configs per target (e.g. Cartwheel 9 + 12 + 10
+ 13 s; NGC628 97 + 124 + 154 + 166 s); the new compose writes both images in one pass.

SC-004 first failed (NGC628 14.7 %, per-edge seams up to 12 %): tiles of one filter sit on
different pedestals. Fixed by background matching in merge (research R4 amendment); re-measured
as above. Per-edge seams (8× reduced, step at each file edge relative to the covering file):
NGC628 ≤ 2.7 %; CassiopeiaA ≤ 2.1 % on all edges with large samples, with three small edges
(114–461 px) at 4–10 %, within the metric's noise where the covering tile itself steps 4–8 %.

Known artefact: small colour fringes (green/red streaks) at some MIRI tile corners in
CassiopeiaA, where only part of the MIRI filters cover the pixel; the colour there comes from
fewer filters.

Before/after images (old masked composite | background | LRGB composite):
`/private/tmp/claude-501/s/351445257186/scratchpad/{CassiopeiaA,Cartwheel,NGC628}_before_after.png`.

**Awaiting owner acceptance** before re-running the remaining targets.
