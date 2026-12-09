#!/usr/bin/env python
"""Find public JWST targets worth downloading for jwstcomp, ranked by filter coverage.

Queries MAST for all public Level-3 NIRCam and MIRI imaging (cached for a day), groups
the observations by position on the sky, drops calibration, solar-system, blank-field and
deep-survey pointings, marks the targets you already have, and ranks the rest: more
distinct filters is better, and having both NIRCam and MIRI earns a bonus.

    python tools/find_targets.py                     # top 30 candidates
    python tools/find_targets.py --need-miri --limit 50
    python tools/find_targets.py --kind nebula       # only candidates whose class matches
    python tools/find_targets.py --files 3           # the i2d files of candidate 3 (or a name)
    python tools/find_targets.py --download 3 --to NewTarget
    python tools/find_targets.py --download 3 --to NewTarget --program 1783

Needs astroquery:  uv pip install --python .venv "jwstcomp[tools]"
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jwstcomp import filters  # noqa: E402

CACHE = Path.home() / ".cache" / "jwstcomp" / "mast_jwst_imaging.ecsv"
CACHE_MAX_AGE_S = 24 * 3600
GROUP_RADIUS_ARCMIN = 3.0  # observations closer than this (chained) form one candidate
BOTH_INSTRUMENTS_BONUS = 3
MIN_NIRCAM_FILTERS = 3  # a background palette needs a few NIRCam filters

# Pointings that are not one extended object (or not sky): never candidates.
SKIP_PROPOSAL_TYPES = {"CAL", "ENG"}
SKIP_OBS_ID = re.compile(r"-sub\d|brightsky|mask|grism|-fnd", re.IGNORECASE)
SKIP_CLASS = re.compile(
    r"calibration|solar system|blank field|field galaxies|high-redshift|quasar|"
    r"\b[abfgkmo] dwarfs|white dwarf|brown dwarf|exoplanet|photometric|lensed",
    re.IGNORECASE)
DEEP_FIELD_NAMES = re.compile(
    r"cosmos|goods|uds|egs|ceers|jades|primer|ngdeep|hudf|xdf|cosmic-dawn|panoramic|"
    r"glass|uncover|pears|frontier|parallel|-par\b|^par-|blank|deep-field|^unknown$|_cat$|"
    r"^gs-|^gn-|^uds|^abell|^macs|^rxj|^smacs|^el-gordo|^whl|^plck|^sdss",
    re.IGNORECASE)
# Deep extragalactic surveys and lensing clusters: many filters, but no single extended object.
SURVEY_CLASS = re.compile(r"high latitude field|clusters of galaxies", re.IGNORECASE)
SURVEY_TITLE = re.compile(
    r"early universe|reioni[sz]ation|high-redshift|redshift|z ?~ ?\d|cosmic (origins|dawn|evolution|noon)|"
    r"deep field|galaxy assembly|distant universe|pure-parallel|parallel|lens|wide survey|"
    r"legacy field|cosmos|goods|ceers|candels|frontier field|first galaxies", re.IGNORECASE)


@dataclass
class Candidate:
    name: str
    ra: float
    dec: float
    kind: str
    nircam: list[str]
    miri: list[str]
    programs: list[str]
    names: list[str]
    extent_arcmin: tuple[float, float]
    rows: list[int] = field(repr=False, default_factory=list)
    have: str | None = None  # local target directory covering it

    @property
    def score(self) -> int:
        both = BOTH_INSTRUMENTS_BONUS if self.nircam and self.miri else 0
        return len(self.nircam) + len(self.miri) + both

    @property
    def span_um(self) -> tuple[float, float]:
        waves = [filters.FILTERS[f].pivot_nm / 1000 for f in self.nircam + self.miri]
        return (min(waves), max(waves)) if waves else (0.0, 0.0)


def query_mast(refresh: bool = False):
    """All public Level-3 NIRCam/MIRI science imaging (astropy Table), cached for a day."""
    from astropy.table import Table

    if not refresh and CACHE.exists() and time.time() - CACHE.stat().st_mtime < CACHE_MAX_AGE_S:
        return _unmask(Table.read(CACHE))
    from astroquery.mast import Observations

    print("Querying MAST for public JWST imaging…", file=sys.stderr)
    t = Observations.query_criteria(
        obs_collection="JWST", instrument_name=["NIRCAM/IMAGE", "MIRI/IMAGE"], calib_level=3,
        dataproduct_type="image", intentType="science", dataRights="PUBLIC")
    keep = ["obsid", "obs_id", "target_name", "target_classification", "instrument_name",
            "filters", "proposal_id", "proposal_type", "s_ra", "s_dec", "s_region",
            "t_obs_release", "obs_title"]
    t = _unmask(t[keep])
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    t.write(CACHE, overwrite=True)
    return t


def _unmask(t):
    """Masked cells → '' (text) or NaN (numbers), so str() never yields '--'."""
    from astropy.table import Table

    t = Table(t, masked=False, copy=False) if not t.has_masked_columns else t
    for name in t.colnames:
        col = t[name]
        if hasattr(col, "filled"):
            t[name] = col.filled("" if col.dtype.kind in "US" else np.nan)
    return t


def filter_name(text: str) -> str | None:
    """The defining filter of a MAST 'filters' value such as 'F444W;F470N', or None."""
    chosen = filters.choose_filter(filters.filter_tokens(text or ""))
    return chosen if chosen in filters.FILTERS else None


def usable_rows(t) -> np.ndarray:
    """Indices of rows that can feed jwstcomp: full-frame imaging of a fixed sky target."""
    keep = []
    for i, r in enumerate(t):
        if str(r["proposal_type"]) in SKIP_PROPOSAL_TYPES:
            continue
        if SKIP_OBS_ID.search(str(r["obs_id"])) or not filter_name(str(r["filters"])):
            continue
        if SKIP_CLASS.search(str(r["target_classification"])):
            continue
        if not (np.isfinite(r["s_ra"]) and np.isfinite(r["s_dec"])):
            continue
        keep.append(i)
    return np.array(keep, dtype=int)


def group_rows(ra: np.ndarray, dec: np.ndarray, radius_arcmin: float) -> np.ndarray:
    """Group label per position: positions within ``radius_arcmin`` of each other (chained)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    r, d = np.radians(ra), np.radians(dec)
    xyz = np.column_stack([np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)])
    chord = 2 * np.sin(np.radians(radius_arcmin / 60) / 2)
    pairs = cKDTree(xyz).query_pairs(chord, output_type="ndarray")
    n = len(ra)
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    return connected_components(graph, directed=False)[1]


def _extent(regions: list[str], dec0: float) -> tuple[float, float]:
    """Width × height (arcmin) of the box around all footprint polygons."""
    xs, ys = [], []
    for reg in regions:
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", reg)]
        xs += nums[0::2]
        ys += nums[1::2]
    if not xs:
        return (0.0, 0.0)
    xs = np.unwrap(np.radians(xs))
    w = np.degrees(xs.max() - xs.min()) * np.cos(np.radians(dec0)) * 60
    return (float(w), float((max(ys) - min(ys)) * 60))


def _kind(classes: list[str]) -> str:
    named = [c for c in classes if c]
    if not named:
        return "?"
    return Counter(named).most_common(1)[0][0]


def is_survey(names: list[str], classes: list[str], titles: list[str]) -> bool:
    """Most of a group's observations are deep-field or lensing-cluster pointings (judged
    by target name, class and programme title)."""
    hits = sum(bool(DEEP_FIELD_NAMES.search(n) or SURVEY_CLASS.search(c) or SURVEY_TITLE.search(t))
               for n, c, t in zip(names, classes, titles))
    return hits * 2 >= len(names)


def candidates(t, radius_arcmin: float = GROUP_RADIUS_ARCMIN,
               surveys: bool = False) -> list[Candidate]:
    rows = usable_rows(t)
    if rows.size == 0:
        return []
    labels = group_rows(np.asarray(t["s_ra"][rows], float), np.asarray(t["s_dec"][rows], float),
                        radius_arcmin)
    out = []
    for label in np.unique(labels):
        idx = rows[labels == label]
        sub = t[idx]
        names = [str(n) for n in sub["target_name"]]
        classes = [str(c) for c in sub["target_classification"]]
        titles = [str(x) for x in sub["obs_title"]]
        if not surveys and is_survey(names, classes, titles):
            continue
        by_inst: dict[str, set[str]] = {"NIRCAM": set(), "MIRI": set()}
        for r in sub:
            by_inst[str(r["instrument_name"]).split("/")[0]].add(filter_name(str(r["filters"])))
        order = lambda fs: sorted(fs, key=lambda f: filters.FILTERS[f].pivot_nm)
        ra, dec = float(np.median(sub["s_ra"])), float(np.median(sub["s_dec"]))
        out.append(Candidate(
            name=Counter(names).most_common(1)[0][0], ra=ra, dec=dec,
            kind=_kind(classes),
            nircam=order(by_inst["NIRCAM"]), miri=order(by_inst["MIRI"]),
            programs=sorted({str(p) for p in sub["proposal_id"]}),
            names=[n for n, _ in Counter(names).most_common(4)],
            extent_arcmin=_extent([str(s) for s in sub["s_region"]], dec), rows=list(idx)))
    return out


def local_targets(root: Path) -> list[tuple[str, float, float]]:
    """(directory, RA, Dec) of each target directory under ``root`` with i2d files."""
    from astropy.io import fits

    found = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        files = sorted(d.glob("*_i2d.fits"))
        if not files:
            continue
        h = fits.getheader(files[0], 0)
        if h.get("TARG_RA") is not None and h.get("TARG_DEC") is not None:
            found.append((d.name, float(h["TARG_RA"]), float(h["TARG_DEC"])))
    return found


def mark_local(cands: list[Candidate], t, local, radius_arcmin: float) -> None:
    """Set ``have`` on candidates with an observation within ``radius_arcmin`` of a local target."""
    for c in cands:
        ra = np.radians(np.asarray(t["s_ra"][c.rows], float))
        dec = np.radians(np.asarray(t["s_dec"][c.rows], float))
        for name, lra, ldec in local:
            cosd = (np.sin(dec) * np.sin(np.radians(ldec))
                    + np.cos(dec) * np.cos(np.radians(ldec)) * np.cos(ra - np.radians(lra)))
            if np.degrees(np.arccos(np.clip(cosd, -1, 1))).min() * 60 <= radius_arcmin:
                c.have = name
                break


def rank(cands: list[Candidate], need_miri: bool, min_nircam: int, kind: str | None,
         include_have: bool) -> list[Candidate]:
    keep = [c for c in cands if len(c.nircam) >= min_nircam and (c.miri or not need_miri)
            and (include_have or not c.have)
            and (not kind or re.search(kind, c.kind + " " + " ".join(c.names), re.IGNORECASE))]
    return sorted(keep, key=lambda c: (-c.score, -(c.span_um[1] - c.span_um[0]),
                                       -c.extent_arcmin[0] * c.extent_arcmin[1], c.name))


def print_table(ranked: list[Candidate], limit: int) -> None:
    print(f"{'#':>3}  {'score':>5}  {'target':<26} {'RA':>8} {'Dec':>8}  {'size′':>9}  "
          f"{'NIRCam':<40} {'MIRI':<36} {'kind'}")
    for i, c in enumerate(ranked[:limit], 1):
        size = f"{c.extent_arcmin[0]:.0f}×{c.extent_arcmin[1]:.0f}"
        nir = " ".join(f[1:] for f in c.nircam)
        mir = " ".join(f[1:] for f in c.miri)
        flag = f"  [have: {c.have}]" if c.have else ""
        print(f"{i:>3}  {c.score:>5}  {c.name[:26]:<26} {c.ra:8.3f} {c.dec:+8.3f}  {size:>9}  "
              f"{nir[:40]:<40} {mir[:36]:<36} {c.kind[:40]}{flag}")
    print(f"\n{len(ranked)} candidates ({min(limit, len(ranked))} shown). Filters without the "
          "leading F. Programs and alternative names: --files N.", file=sys.stderr)


def pick(ranked: list[Candidate], which: str) -> Candidate:
    if which.isdigit():
        n = int(which)
        if not 1 <= n <= len(ranked):
            sys.exit(f"no candidate #{n} (1–{len(ranked)})")
        return ranked[n - 1]
    hits = [c for c in ranked if any(which.lower() in n.lower() for n in c.names)]
    if not hits:
        sys.exit(f"no candidate named like {which!r}")
    return hits[0]


def product_list(t, c: Candidate, programs: list[str] | None = None):
    """The candidate's Level-3 i2d files (astropy Table of MAST products), optionally only
    those of the given proposal IDs."""
    from astroquery.mast import Observations

    products = Observations.get_product_list([str(o) for o in t["obsid"][c.rows]])
    keep = [i for i, r in enumerate(products)
            if str(r["productSubGroupDescription"]) == "I2D" and int(r["calib_level"]) == 3
            and str(r["productFilename"]).endswith("_i2d.fits")
            and not SKIP_OBS_ID.search(str(r["productFilename"]))
            and (not programs or _program(str(r["productFilename"])) in programs)]
    products = products[keep]
    _, first = np.unique(np.asarray(products["productFilename"], str), return_index=True)
    return products[np.sort(first)]


def _program(filename: str) -> str:
    """Proposal ID of a JWST product file name (jw01783-o003_... → 1783)."""
    m = re.match(r"jw(\d{5})", filename)
    return str(int(m.group(1))) if m else ""


def show_files(t, c: Candidate, programs: list[str] | None = None) -> None:
    products = product_list(t, c, programs)
    total = float(np.nansum(np.asarray(products["size"], float)))
    print(f"{c.name}  RA {c.ra:.4f}  Dec {c.dec:+.4f}  programs {', '.join(c.programs)}")
    print(f"other names: {', '.join(c.names)}")
    print(f"class: {c.kind}\n")
    for r in products:
        print(f"  {r['productFilename']:<60} {float(r['size']) / 1e9:6.2f} GB")
    print(f"\n{len(products)} files, {total / 1e9:.1f} GB")


def download(t, c: Candidate, to: Path, programs: list[str] | None = None) -> None:
    from astroquery.mast import Observations

    products = product_list(t, c, programs)
    total = float(np.nansum(np.asarray(products["size"], float)))
    print(f"Downloading {len(products)} files ({total / 1e9:.1f} GB) for {c.name} into {to}/")
    to.mkdir(parents=True, exist_ok=True)
    Observations.download_products(products, download_dir=str(to), flat=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--limit", type=int, default=30, help="rows to show (default 30)")
    ap.add_argument("--need-miri", action="store_true", help="only targets with MIRI imaging")
    ap.add_argument("--min-nircam", type=int, default=MIN_NIRCAM_FILTERS,
                    help=f"fewest NIRCam filters (default {MIN_NIRCAM_FILTERS})")
    ap.add_argument("--kind", help="regex on class and names, e.g. 'nebula|cluster' or 'spiral'")
    ap.add_argument("--radius", type=float, default=GROUP_RADIUS_ARCMIN,
                    help=f"grouping radius in arcmin (default {GROUP_RADIUS_ARCMIN:g})")
    ap.add_argument("--root", type=Path, default=Path.cwd(),
                    help="folder holding your target directories (default: current)")
    ap.add_argument("--include-have", action="store_true", help="also list targets you have")
    ap.add_argument("--surveys", action="store_true",
                    help="keep deep extragalactic fields and lensing clusters")
    ap.add_argument("--refresh", action="store_true", help="re-query MAST, ignoring the cache")
    ap.add_argument("--files", metavar="N|NAME", help="list the i2d files of one candidate")
    ap.add_argument("--download", metavar="N|NAME", help="download one candidate's i2d files")
    ap.add_argument("--to", type=Path, help="directory for --download (a new target directory)")
    ap.add_argument("--program", action="append", metavar="ID",
                    help="with --files/--download: only this proposal ID (repeatable)")
    args = ap.parse_args(argv)
    if args.download and not args.to:
        ap.error("--download needs --to DIR")

    programs = [str(int(p)) for p in args.program] if args.program else None
    t = query_mast(args.refresh)
    cands = candidates(t, args.radius, args.surveys)
    mark_local(cands, t, local_targets(args.root), args.radius)
    ranked = rank(cands, args.need_miri, args.min_nircam, args.kind, args.include_have)
    if args.files:
        show_files(t, pick(ranked, args.files), programs)
    elif args.download:
        download(t, pick(ranked, args.download), args.to, programs)
    else:
        print_table(ranked, args.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
