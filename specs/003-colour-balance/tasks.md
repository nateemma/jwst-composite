# Tasks: Balanced Colour and MIRI Overlay

- [X] T001 Prototype variants on NGC7320, CassiopeiaA, NGC628 previews; owner picks direction
- [X] T002 Merge: separate tile groups share one sky level (src/jwstcomp/merge.py, MERGE_VERSION 3) + tests
- [X] T003 Palette hue span (src/jwstcomp/palette.py) + test
- [X] T004 Brightest-channel stretch drive (src/jwstcomp/stretch.py) + test
- [X] T005 lrgb: balance_factors, scale_channels, saturate (fade, per-pixel limit), sky_level, emission, match_gain, overlay (src/jwstcomp/lrgb.py) + tests
- [X] T006 Settings: saturation, miri_strength, miri_threshold; renamed-key errors; soft 0.08; background/overlay groups and palettes (src/jwstcomp/settings.py) + tests
- [X] T007 Compose render: balanced background, MIRI overlay, max-drive PNGs, RENDER_VERSION 2 (src/jwstcomp/compose.py)
- [X] T008 `filters TARGET` shows palette role (src/jwstcomp/cli.py) + test
- [X] T009 Constitution 2.0.0 (Principle I)
- [X] T010 README colour and settings sections
- [X] T011 Full-resolution NGC7320, CassiopeiaA, NGC628; measurements in validation.md; owner review
- [X] T012 Commit (owner accepted NGC7320, CassiopeiaA, NGC628 renders 2026-12-08)
- [X] T013 Re-run remaining targets (re-align required: FR-009); results in validation.md
