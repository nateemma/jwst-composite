"""The ``jwstcomp`` command (contracts/cli.md)."""

from __future__ import annotations

import argparse
import logging
import sys
import warnings
from pathlib import Path

EXIT_OK, EXIT_STEP_FAILED, EXIT_INVALID = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jwstcomp", description="JWST colour composite pipeline")
    sub = p.add_subparsers(dest="command", required=True)

    def targets(sp):
        sp.add_argument("targets", nargs="*", type=Path, metavar="TARGET",
                        help="target directories")
        sp.add_argument("--all", action="store_true",
                        help="every subdirectory of the current directory with *_i2d.fits files")
        sp.add_argument("-v", "--verbose", action="store_true", help="debug output")
        sp.add_argument("-q", "--quiet", action="store_true", help="warnings and errors only")

    r = sub.add_parser("run", help="run pipeline steps")
    targets(r)
    r.add_argument("--steps", default="align,merge,compose",
                   help="comma-separated subset of align,merge,compose (default: all)")
    r.add_argument("--force", action="store_true", help="re-run steps even if up to date")
    r.add_argument("--preview", type=int, metavar="N",
                   help="merge and compose from layers block-averaged by N (≥ 2)")
    r.add_argument("-j", "--jobs", type=int, metavar="N",
                   help="exposures to align / filters to merge at once "
                        "(default: as many as CPU cores and memory allow)")

    c = sub.add_parser("check", help="validate settings and report what is out of date")
    targets(c)

    f = sub.add_parser("filters", help="print the filter table, or a target's palette")
    f.add_argument("target", nargs="?", type=Path, metavar="TARGET",
                   help="show the colours this target's filters get (rank and table palettes)")
    f.add_argument("-v", "--verbose", action="store_true", help=argparse.SUPPRESS)
    f.add_argument("-q", "--quiet", action="store_true", help=argparse.SUPPRESS)
    return p


def _setup_logging(verbose: bool, quiet: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING if quiet else logging.INFO
    logging.basicConfig(level=level, format="%(message)s", force=True)
    from astropy.wcs import FITSFixedWarning

    warnings.filterwarnings("ignore", category=FITSFixedWarning)
    logging.getLogger("astropy").setLevel(logging.WARNING)


def _targets(args, parser) -> list[Path]:
    from jwstcomp.pipeline import discover_targets

    if args.all and args.targets:
        parser.error("give TARGET directories or --all, not both")
    if args.all:
        found = discover_targets(Path("."))
        if not found:
            parser.error("--all: no subdirectories with *_i2d.fits files here")
        return found
    if not args.targets:
        parser.error("give at least one TARGET directory, or --all")
    return args.targets


def _print_errors(errors: list[str]) -> None:
    print("Settings errors (nothing was changed):", file=sys.stderr)
    for e in errors:
        print(f"  ✗ {e}", file=sys.stderr)


def _rgb(c) -> str:
    return "(" + ", ".join(f"{v:.2f}" for v in c) + ")"


def cmd_filters(target: Path | None = None) -> int:
    from jwstcomp.filters import FILTERS

    if target is not None:
        from jwstcomp import fitsio, settings
        from jwstcomp.palette import Palette

        exposures = fitsio.find_exposures(target)
        if not exposures:
            print(f"{target}: no *_i2d.fits files", file=sys.stderr)
            return EXIT_INVALID
        try:
            s = settings.load(target, exposures)
        except settings.SettingsError as exc:
            _print_errors(exc.errors)
            return EXIT_INVALID
        groups = settings.filter_groups(exposures, s)
        rank = {}
        for part, pal in (("background", settings.palette(groups, s)),
                          ("overlay", settings.overlay_palette(groups, s))):
            for f in pal.filters:
                rank[f.name] = (part, pal.colour(f))
        present = [g.filter for g in groups]
        table = Palette.for_filters(present, "table")
        print(f"{target}: {len(present)} filters, shortest → longest")
        print(f"{'filter':8} {'instrument':10} {'pivot':>7}  {'used in':10}  {'rank (default)':20}  table")
        for f in sorted(present, key=lambda f: f.pivot_nm):
            part, colour = rank.get(f.name, ("-", f.colour))
            print(f"{f.name:8} {f.instrument:10} {f.pivot_nm:7.0f}  {part:10}  {_rgb(colour):20}  {_rgb(table.colour(f))}")
        return EXIT_OK

    print(f"{'filter':8} {'instrument':10} {'min':>7} {'pivot':>7} {'max':>7}  table colour (r, g, b)")
    for f in sorted(FILTERS.values(), key=lambda f: f.pivot_nm):
        lo, mid, hi = f.wavelength_nm
        print(f"{f.name:8} {f.instrument:10} {lo:7.0f} {mid:7.0f} {hi:7.0f}  {f.colour}")
    return EXIT_OK


def cmd_run(args, parser) -> int:
    from jwstcomp import pipeline
    from jwstcomp.settings import SettingsError

    steps = tuple(s.strip() for s in args.steps.split(",") if s.strip())
    for s in steps:
        if s in pipeline.REMOVED_STEPS:
            parser.error(f"--steps: '{s}' was removed: {pipeline.REMOVED_STEPS[s]}")
    bad = [s for s in steps if s not in pipeline.STEPS]
    if bad or not steps:
        parser.error(f"--steps: unknown step(s) {bad}; choose from {', '.join(pipeline.STEPS)}")
    if args.preview is not None and args.preview < 2:
        parser.error("--preview must be an integer ≥ 2")
    targets = _targets(args, parser)

    plans, errors = [], []
    for t in targets:
        try:
            plans.append(pipeline.prepare(t))
        except SettingsError as exc:
            errors.extend(exc.errors)
    if errors:
        _print_errors(errors)
        return EXIT_INVALID

    failed = False
    for plan in plans:
        print(f"== {plan.target}")
        for w in plan.warnings:
            logging.getLogger("jwstcomp").warning("  ! %s", w)
        for step, status in pipeline.run(plan, steps, args.force, args.preview, args.jobs):
            print(f"  {step}: {status}")
            failed |= status.startswith("failed")
    return EXIT_STEP_FAILED if failed else EXIT_OK


def cmd_check(args, parser) -> int:
    from jwstcomp import pipeline
    from jwstcomp.settings import SettingsError

    targets = _targets(args, parser)
    invalid = False
    for t in targets:
        print(f"== {t}")
        try:
            plan = pipeline.prepare(t)
        except SettingsError as exc:
            invalid = True
            for e in exc.errors:
                print(f"  ✗ {e}")
            continue
        for w in plan.warnings:
            print(f"  ! {w}")
        for step, status in pipeline.check_status(plan):
            print(f"  {step}: {status}")
    return EXIT_INVALID if invalid else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose, args.quiet)
    if args.command == "filters":
        return cmd_filters(args.target)
    if args.command == "run":
        return cmd_run(args, parser)
    return cmd_check(args, parser)
