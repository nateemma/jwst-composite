# Contract delta: `jwstcomp` command line

Changes to [001 cli contract](../../001-pipeline-rework/contracts/cli.md); everything else holds.

## `jwstcomp run`

```
jwstcomp run [TARGET ...] [--all] [--steps STEPS] [--force] [--preview N] [-j N] [-v | -q]
```

| Option | Change |
|--------|--------|
| `--steps` | Subset of `align,merge,compose` (default all, run in that order). `configs` is no longer a step: using it is an error naming the replacement (`jwstcomp.yaml`). |
| `--config` | Removed (argument error, exit 2). |
| `--force` | Re-run the selected steps even when up to date. |
| `--preview N` | `merge` and `compose` work on layers block-averaged by N; outputs `background_preview.png`, `composite_preview.png`. |

Per-target status lines: `align: …`, `merge: ran (9 filters, 3 rebuilt)`, `compose: ran (41 s)`
or `up-to-date`. A step whose inputs are missing reports `skipped (run align first)`.

## `jwstcomp check`

Validates `jwstcomp.yaml` (if present), warns about ignored `config*.yaml`, and reports which of
`align`, `merge`, `compose` are out of date. Exit `0` if valid, `2` otherwise.

## `jwstcomp filters`

Unchanged; with a TARGET it reflects exclusions from that target's settings.
