# Legacy scripts

These are the scripts that made up the pipeline before `jwstcomp` (see the git tag/commit
"Baseline: JWST composite image pipeline as-is"), plus ad hoc experiments. They are kept
unchanged so old renders can be reproduced for comparison. They are **not** used by
`jwstcomp` and are not maintained.

Run them from the repository root with a bare target name, as before (they build paths
like `NGC628/config.yaml` relative to the current directory; Python finds their sibling
modules because a script's own folder is on the import path):

```sh
pip install -e '.[experiments]' scikit-image opencv-python blend_modes psd-tools xgboost
python experiments/legacy/CreateAlignedImages.py NGC628
```

Known problems that `jwstcomp` fixes (specs/001-pipeline-rework/research.md):

- MIRI filters and several NIRCam filters are coloured from matplotlib's `afmhot`
  instead of the filter table, giving brown/maroon tones.
- HSV hue averaging and RGB interpolation of complementary colours mute colours.
- Segmentation masks are built from normalised source label numbers.
- `scale_data` divides by `vmax` instead of `vmax - vmin`; `load_image_file` fails with
  `norm=True`.
- 8-bit PNG intermediates are renormalised after every layer.
- Output images are rotated 180° from the standard north-up, east-left orientation.
