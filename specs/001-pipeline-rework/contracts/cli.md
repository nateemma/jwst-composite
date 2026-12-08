# Contract: `jwstcomp` command line

> **Superseded by feature 002** (2026-12-08): per-file layer configs, the `configs` step and
> `--config` were retired. See [002 contracts](../../002-lrgb-tile-merge/contracts/).

Installed as the `jwstcomp` console script; also runnable as `python -m jwstcomp`.

## `jwstcomp run`

```
jwstcomp run [TARGET ...] [--all] [--steps STEPS] [--config NAME ...]
             [--force] [--preview N] [-v | -q]
```

| Option | Meaning |
|--------|---------|
| `TARGET ...` | One or more target directories. |
| `--all` | Every subdirectory of the current directory that contains `*_i2d.fits` and does not start with `_` or `.`. Mutually exclusive with `TARGET`. |
| `--steps` | Comma-separated subset of `align,configs,compose`. Default: all three. Executed as: write configs, align, compose (configs first because it is cheap and all configs are validated before slow work). |
| `--config NAME` | Compose only these configs (file name or output `name`), plus any composites they depend on. Repeatable. |
| `--force` | Re-run the selected steps even when up to date. For `configs`, overwrite existing generated configs. |
| `--preview N` | Compose from layers block-averaged by factor N (integer ≥ 2); writes `<name>_preview.png`. Does not affect `align`. |
| `-v` / `-q` | Debug / warnings-only logging. Default: info. |

Behaviour:
- All configs needed by the run are loaded and validated **before** any step runs; any error
  aborts with exit code 2 and no output files changed.
- Per target, prints one line per step: `align: ran (14 layers, 312 s)`, `compose: up-to-date`, ...
- Exit codes: `0` success; `1` a step failed for at least one target (other targets still run);
  `2` invalid arguments or invalid config.

## `jwstcomp check`

```
jwstcomp check [TARGET ...] [--all]
```

Loads and validates every `config*.yaml`, prints legacy-mapping warnings and errors, reports which
steps are out of date. Changes nothing. Exit `0` if all configs are valid, `2` otherwise.

## `jwstcomp filters`

Prints the filter table (name, instrument, wavelengths, colour). Changes nothing.

## Wrapper

`run_pipeline.sh <target>` runs `jwstcomp run <target>` for backward compatibility.
