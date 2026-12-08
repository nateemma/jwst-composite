"""Step orchestration: align → merge → compose, with up-to-date checks.

``prepare`` does every cheap check for a target (discovery, settings validation) so the CLI
can validate all targets before any slow work starts.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from jwstcomp import align, compose, fitsio, layers, merge, settings
from jwstcomp.settings import FilterGroup, Settings, SettingsError

log = logging.getLogger(__name__)

STEPS = ("align", "merge", "compose")
REMOVED_STEPS = {"configs": "per-file layer configs were retired; use an optional jwstcomp.yaml "
                            "(see README) instead"}


@dataclass
class Plan:
    target: Path
    exposures: list
    settings: Settings
    groups: list[FilterGroup]
    warnings: list[str] = field(default_factory=list)


def discover_targets(root: Path = Path(".")) -> list[Path]:
    """Subdirectories holding ``*_i2d.fits`` files, skipping names starting with _ or ."""
    return sorted(
        d for d in Path(root).iterdir()
        if d.is_dir() and not d.name.startswith(("_", ".")) and any(d.glob(f"*{fitsio.I2D_SUFFIX}"))
    )


def prepare(target: Path) -> Plan:
    """Discover inputs and validate the target's settings. Raises SettingsError listing
    every problem. Writes nothing."""
    target = Path(target)
    if not target.is_dir():
        raise SettingsError([f"{target}: not a directory"])
    exposures = fitsio.find_exposures(target)
    try:
        s = settings.load(target, exposures)
    except SettingsError as exc:
        raise SettingsError([f"{target.name}: {e}" for e in exc.errors]) from None
    groups = settings.filter_groups(exposures, s)
    warnings = []
    legacy = settings.legacy_configs(target)
    if legacy:
        warnings.append(f"{len(legacy)} old layer config(s) ignored "
                        f"({', '.join(p.name for p in legacy)}); the flow is fixed now, "
                        f"tune it with {settings.SETTINGS_FILE}")
    return Plan(target, exposures, s, groups, warnings)


def _merged_missing(plan: Plan, preview) -> list[str]:
    return [g.name for g in plan.groups
            if not merge.merged_path(plan.target, g.name, preview).exists()]


def _merged_stale(plan: Plan, preview) -> list[str]:
    """Filters whose merged layer is older than its aligned files (or from another rule)."""
    return [g.name for g in plan.groups if not merge.is_up_to_date(
        merge.merged_path(plan.target, g.name, preview),
        [layers.aligned_path(plan.target, s) for s in g.stems
         if layers.aligned_path(plan.target, s).exists()],
        g.stems)]


def _render(target: Path, s: Settings, groups, preview) -> float:
    t0 = time.monotonic()
    compose.render(target, s, groups, preview)
    return time.monotonic() - t0


def run(plan: Plan, steps: tuple[str, ...] = STEPS, force: bool = False,
        preview: int | None = None, jobs: int | None = None) -> list[tuple[str, str]]:
    """Execute the selected steps for one prepared target. Returns (step, status) pairs."""
    target = plan.target
    status: list[tuple[str, str]] = []
    if not plan.exposures:
        return [("all", "skipped (no *_i2d.fits files)")]

    if "align" in steps:
        try:
            status.append(("align", align.align_target(target, force=force, jobs=jobs)))
        except Exception as exc:  # report and carry on with other targets
            log.exception("align failed for %s", target)
            return status + [("align", f"failed ({exc})")]

    if "merge" in steps:
        if "align" not in steps and not align.is_up_to_date(
                target, plan.exposures, align.compute_fingerprint(plan.exposures)):
            return status + [("merge", "skipped (aligned layers are out of date: include align)")]
        try:
            result = merge.merge_target(target, plan.groups, plan.exposures, preview, force, jobs)
        except Exception as exc:
            log.exception("merge failed for %s", target)
            return status + [("merge", f"failed ({exc})")]
        status.append(("merge", result))
        if result.startswith("skipped"):
            return status

    if "compose" in steps:
        missing = _merged_missing(plan, preview)
        stale = [] if missing or "merge" in steps else _merged_stale(plan, preview)
        if missing:
            status.append(("compose", f"skipped (run merge first: {', '.join(missing)})"))
        elif stale:
            status.append(("compose", f"skipped (merged layers are out of date: include merge; "
                                      f"{', '.join(stale)})"))
        elif not force and compose.is_up_to_date(target, plan.settings, plan.groups, preview):
            status.append(("compose", "up-to-date"))
        else:
            try:
                seconds = _render(target, plan.settings, plan.groups, preview)
                status.append(("compose", f"ran ({seconds:.0f} s)"))
            except Exception as exc:
                log.exception("compose failed for %s", target)
                status.append(("compose", f"failed ({exc})"))
    return status


def check_status(plan: Plan, preview=None) -> list[tuple[str, str]]:
    """Report which steps are out of date, without changing anything."""
    target = plan.target
    if not plan.exposures:
        return [("all", "no *_i2d.fits files")]
    fp = align.compute_fingerprint(plan.exposures)
    aligned = align.is_up_to_date(target, plan.exposures, fp)
    out = [("align", "up-to-date" if aligned else "out of date")]
    stale = _merged_stale(plan, preview)
    out.append(("merge", f"out of date ({', '.join(stale)})" if stale else "up-to-date"))
    ok = not stale and compose.is_up_to_date(target, plan.settings, plan.groups, preview)
    out.append(("compose", "up-to-date" if ok else "out of date"))
    return out
