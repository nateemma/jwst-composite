"""Step orchestration: configs → align → compose, with up-to-date checks (research.md R6).

``prepare`` does every cheap check for a target (discovery, config generation in memory,
validation) so the CLI can validate all targets before any slow work starts.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from jwstcomp import align, compose, config, fitsio, layers, resources
from jwstcomp.config import CompositeConfig, ConfigError

log = logging.getLogger(__name__)

STEPS = ("align", "configs", "compose")


@dataclass
class Plan:
    target: Path
    exposures: list
    pending: dict[Path, dict]  # generated configs to write
    configs: list[CompositeConfig]  # all valid configs, dependency order
    selected: list[CompositeConfig]  # configs to compose (with dependencies)
    warnings: list[str] = field(default_factory=list)


def discover_targets(root: Path = Path(".")) -> list[Path]:
    """Subdirectories holding ``*_i2d.fits`` files, skipping names starting with _ or ."""
    return sorted(
        d for d in Path(root).iterdir()
        if d.is_dir() and not d.name.startswith(("_", ".")) and any(d.glob(f"*{fitsio.I2D_SUFFIX}"))
    )


def _select(configs: list[CompositeConfig], wanted: list[str] | None) -> list[CompositeConfig]:
    if not wanted:
        return configs
    by_name = {c.name: c for c in configs}
    keys = {c.path.name: c for c in configs} | by_name | {c.path.stem: c for c in configs}
    missing = [w for w in wanted if w not in keys]
    if missing:
        raise ConfigError([f"no config named {', '.join(missing)}"])
    chosen: set[str] = set()

    def add(c: CompositeConfig):
        if c.name not in chosen:
            chosen.add(c.name)
            for dep in c.dependencies:
                add(by_name[dep])

    for w in wanted:
        add(keys[w])
    return [c for c in configs if c.name in chosen]


def prepare(
    target: Path, steps: tuple[str, ...] = STEPS, wanted: list[str] | None = None,
    force: bool = False,
) -> Plan:
    """Discover inputs and validate configs (including ones about to be generated).

    Raises ConfigError listing every problem. Writes nothing.
    """
    target = Path(target)
    if not target.is_dir():
        raise ConfigError([f"{target}: not a directory"])
    exposures = fitsio.find_exposures(target)
    pending = config.pending_configs(target, exposures, force) if "configs" in steps else {}
    configs: list[CompositeConfig] = []
    selected: list[CompositeConfig] = []
    if "compose" in steps or "configs" in steps:
        try:
            configs = config.order_configs(config.load_target_configs(target, exposures, pending))
        except ConfigError as exc:
            raise ConfigError([f"{target.name}: {e}" for e in exc.errors]) from None
        selected = _select(configs, wanted) if "compose" in steps else []
    warnings = [w for c in configs for w in c.warnings]
    return Plan(target, exposures, pending, configs, selected, warnings)


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return None


def needs_linear(plan: Plan) -> set[str]:
    """Composites that other configs use as a source."""
    return {d for c in plan.configs for d in c.dependencies}


def compose_up_to_date(c: CompositeConfig, target: Path, preview, write_linear: bool) -> bool:
    out = compose.output_paths(c, target, preview)
    outputs = [out.png] + ([out.linear] if write_linear else [])
    out_times = [_mtime(p) for p in outputs]
    if any(t is None for t in out_times):
        return False
    inputs = [c.path] + compose.source_paths(c, target, preview)
    in_times = [_mtime(p) for p in inputs]
    if any(t is None for t in in_times):
        return False
    return min(out_times) >= max(in_times)


def missing_layers(c: CompositeConfig, target: Path) -> list[str]:
    return [s for s in sorted(c.stems) if not layers.aligned_path(target, s).exists()]


def run(plan: Plan, steps: tuple[str, ...] = STEPS, force: bool = False,
        preview: int | None = None, jobs: int | None = None) -> list[tuple[str, str]]:
    """Execute the selected steps for one prepared target. Returns (step, status) pairs."""
    target = plan.target
    status: list[tuple[str, str]] = []

    if "configs" in steps:
        written = config.write_configs(plan.pending)
        status.append(("configs", f"ran (wrote {', '.join(p.name for p in written)})"
                       if written else "up-to-date"))

    if "align" in steps:
        try:
            status.append(("align", align.align_target(target, force=force, jobs=jobs)))
        except Exception as exc:  # report and carry on with other targets
            log.exception("align failed for %s", target)
            status.append(("align", f"failed ({exc})"))
            return status

    if "compose" in steps:
        status.extend(_compose(plan, force, preview, jobs))
    return status


COMPOSE_BYTES_PER_PIXEL = 40  # planar float32 RGB + stretch temporaries + 8-bit image


def _grid_pixels(plan: Plan, preview: int | None) -> int:
    for e in plan.exposures:
        path = layers.aligned_path(plan.target, e.stem)
        if path.exists():
            h = layers.read_layer_header(path)
            if "GRIDNY" in h:
                n = preview if preview and preview > 1 else 1
                return (h["GRIDNY"] // n) * (h["GRIDNX"] // n)
    return 0


def _render(c: CompositeConfig, target: Path, preview, write_linear: bool) -> float:
    """Worker: render one config; returns seconds taken."""
    import warnings

    from astropy.wcs import FITSFixedWarning

    warnings.filterwarnings("ignore", category=FITSFixedWarning)
    t0 = time.monotonic()
    compose.render(c, target, preview, write_linear=write_linear)
    return time.monotonic() - t0


def _compose(plan: Plan, force: bool, preview, jobs: int | None = None) -> list[tuple[str, str]]:
    """Render the selected configs, independent ones in parallel.

    A config starts once the composites it uses are done; if one of them failed or was
    skipped it is skipped too, rather than rendered from stale data.
    """
    target = plan.target
    if not plan.selected:
        return [("compose", "skipped (no configs)")]
    linear_needed = needs_linear(plan)
    names = {c.name for c in plan.selected}
    deps = {c.name: set(c.dependencies) & names for c in plan.selected}
    status: dict[str, str] = {}
    ok: set[str] = set()  # finished or up to date: dependants may start

    def start_or_settle(c: CompositeConfig) -> bool:
        """Settle ``c`` without rendering if possible; True if it must be rendered."""
        bad = sorted(d for d in deps[c.name] if d in status and d not in ok)
        if bad:
            status[c.name] = f"skipped ({', '.join(bad)} not available)"
            return False
        missing = missing_layers(c, target)
        if missing:
            status[c.name] = f"skipped (run align first: {len(missing)} layers missing)"
            return False
        if not force and compose_up_to_date(c, target, preview, c.name in linear_needed):
            status[c.name] = "up-to-date"
            ok.add(c.name)
            return False
        return True

    def finish(c: CompositeConfig, seconds: float | None, exc: BaseException | None) -> None:
        if exc is not None:
            log.error("compose %s failed: %s", c.name, exc, exc_info=exc)
            status[c.name] = f"failed ({exc})"
        else:
            status[c.name] = f"ran ({seconds:.0f} s)"
            ok.add(c.name)

    n = resources.auto_jobs(len(plan.selected), _grid_pixels(plan, preview) * COMPOSE_BYTES_PER_PIXEL, jobs)
    waiting = list(plan.selected)  # dependency order
    if n <= 1:
        for c in waiting:
            if start_or_settle(c):
                try:
                    finish(c, _render(c, target, preview, c.name in linear_needed), None)
                except Exception as exc:  # report and carry on with other configs
                    finish(c, None, exc)
    else:
        log.info("Composing up to %d configs at a time", n)
        with resources.executor(n) as pool:
            running: dict = {}
            while waiting or running:
                for c in list(waiting):
                    if len(running) >= n:
                        break
                    if deps[c.name] - set(status):  # a dependency is still pending
                        continue
                    waiting.remove(c)
                    if start_or_settle(c):
                        running[pool.submit(_render, c, target, preview, c.name in linear_needed)] = c
                if not running:
                    continue
                done, _ = resources.wait_first(running)
                for f in done:
                    c = running.pop(f)
                    exc = f.exception()
                    finish(c, None if exc else f.result(), exc)
    return [(f"compose {c.name}", status[c.name]) for c in plan.selected]


def check_status(plan: Plan, preview=None) -> list[tuple[str, str]]:
    """Report which steps are out of date, without changing anything."""
    target = plan.target
    out = []
    if plan.exposures:
        fp = align.compute_fingerprint(plan.exposures)
        out.append(("align", "up-to-date" if align.is_up_to_date(target, plan.exposures, fp)
                    else "out of date"))
    if plan.pending:
        out.append(("configs", f"would write {', '.join(p.name for p in plan.pending)}"))
    linear_needed = needs_linear(plan)
    for c in plan.configs:
        ok = compose_up_to_date(c, target, preview, c.name in linear_needed)
        out.append((f"compose {c.name}", "up-to-date" if ok else "out of date"))
    return out
