"""Command-line interface: ``hpsa-finder search``, ``report`` and ``cache``."""

from __future__ import annotations

import argparse
import datetime
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

from hpsa_finder import __version__, hrsa, output
from hpsa_finder.config import Settings, find_config, load_settings
from hpsa_finder.constants import DISCIPLINES
from hpsa_finder.finder import MILES, SearchOptions, expand_sites, rank_hpsas
from hpsa_finder.geo import Point, resolve_origin

FORMATS = ("xlsx", "csv", "json", "geojson", "map", "summary")
META_FILE = "run.json"


class UserError(Exception):
    """A problem the user can fix; printed without a traceback."""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hpsa-finder",
        description="Find Health Professional Shortage Areas (HPSAs) by score and distance from any U.S. location.",
    )
    p.add_argument("--version", action="version", version=f"hpsa-finder {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("--config", help="TOML config file (default: ./hpsa-finder.toml if present)")
        sp.add_argument(
            "--cache-dir", default=None, help=f"where HRSA downloads are kept (default {hrsa.DEFAULT_CACHE_DIR})"
        )
        sp.add_argument("--refresh", action="store_true", help="re-download HRSA files even if the cache is fresh")
        sp.add_argument("--hpsa-csv", help="use a local HPSA detail CSV instead of downloading")
        sp.add_argument("--sites-csv", help="use a local health center sites CSV instead of downloading")
        sp.add_argument("-q", "--quiet", action="store_true", help="print nothing but errors")

    s = sub.add_parser("search", help="filter HPSAs and rank them by distance")
    s.add_argument("origin", nargs="?", help="where to measure from: 5-digit ZIP, 'lat,lon' or 'City, ST'")
    s.add_argument("-d", "--discipline", choices=sorted(DISCIPLINES), default=None, help="default primary-care")
    s.add_argument(
        "--min-score", type=float, default=None, help="keep HPSAs at or above this score (config default 21)"
    )
    s.add_argument("--preferred-miles", type=float, default=None, help="flag results within this distance (default 50)")
    s.add_argument("--max-miles", type=float, default=None, help="drop results farther than this")
    s.add_argument(
        "--state",
        action="append",
        default=None,
        metavar="ST",
        help="only these states (repeatable, or comma-separated)",
    )
    s.add_argument(
        "--designation-type",
        action="append",
        default=None,
        metavar="TEXT",
        help="only designation types containing TEXT (repeatable)",
    )
    s.add_argument("--rural-only", action="store_true", default=None, help="only Rural or Partially Rural HPSAs")
    s.add_argument(
        "--include-proposed-withdrawal",
        action="store_true",
        default=None,
        help="also keep HPSAs HRSA proposes to withdraw",
    )
    s.add_argument("--profession", default=None, help="job title used in the job-search links")
    s.add_argument("--no-sites", action="store_true", help="skip expanding health center HPSAs to clinic sites")
    s.add_argument("-o", "--out-dir", default="hpsa-output", help="folder for output files (default ./hpsa-output)")
    s.add_argument(
        "--report-dir", help="dated mode: write to REPORT_DIR/YYYY-MM/ and list changes since the previous run"
    )
    s.add_argument(
        "--format",
        default="xlsx,csv,summary",
        help=f"comma-separated outputs: {', '.join(FORMATS)}, or 'all' (default xlsx,csv,summary)",
    )
    s.add_argument("--top", type=int, default=15, help="rows to print to the terminal (default 15)")
    common(s)

    r = sub.add_parser("report", help="rank a search's clinic sites plus your job openings into a PDF")
    r.add_argument("run_dir", help="folder written by 'hpsa-finder search'")
    r.add_argument("--openings", help="openings CSV (default RUN_DIR/openings.csv if present)")
    r.add_argument(
        "--profiles", help="employer profiles JSON (default RUN_DIR/employer_profiles.json or ./employer_profiles.json)"
    )
    r.add_argument("--credential", default=None, help="credential the openings column refers to, e.g. DO")
    r.add_argument(
        "--max-miles",
        type=float,
        default=None,
        help="clinic sites farther than this are left out of the PDF (config default 100)",
    )
    r.add_argument("--out", help="PDF path (default RUN_DIR/hpsa_location_report.pdf)")
    common(r)

    c = sub.add_parser("cache", help="show or clear downloaded HRSA files")
    c.add_argument("action", choices=("info", "clear"))
    c.add_argument("--cache-dir", default=None)
    return p


def _split(values):
    if values is None:
        return None
    return [x.strip() for v in values for x in str(v).split(",") if x.strip()]


def _settings(args) -> Settings:
    try:
        s = load_settings(find_config(getattr(args, "config", None)))
    except (FileNotFoundError, ValueError) as exc:
        raise UserError(str(exc)) from exc
    overrides = {
        "origin": getattr(args, "origin", None),
        "discipline": getattr(args, "discipline", None),
        "min_score": getattr(args, "min_score", None),
        "preferred_miles": getattr(args, "preferred_miles", None),
        "states": _split(getattr(args, "state", None)),
        "designation_types": _split(getattr(args, "designation_type", None)),
        "rural_only": getattr(args, "rural_only", None),
        "include_proposed_withdrawal": getattr(args, "include_proposed_withdrawal", None),
        "profession": getattr(args, "profession", None),
        "credential": getattr(args, "credential", None),
    }
    if args.command == "search":
        overrides["max_miles"] = args.max_miles
    elif args.command == "report":
        overrides["report_max_miles"] = args.max_miles
    for key, value in overrides.items():
        if value is not None:
            setattr(s, key, value)
    if s.discipline not in DISCIPLINES:
        raise UserError(f"Unknown discipline '{s.discipline}'. Choose from: {', '.join(sorted(DISCIPLINES))}")
    return s


def _cache_kw(args, s: Settings) -> dict:
    kw = {"max_age_days": s.cache_days, "refresh": args.refresh, "quiet": args.quiet}
    if args.cache_dir:
        kw["cache_dir"] = Path(args.cache_dir)
    return kw


def _formats(text: str) -> set[str]:
    wanted = {f.strip().lower() for f in text.split(",") if f.strip()}
    if "all" in wanted:
        return set(FORMATS)
    bad = wanted - set(FORMATS)
    if bad:
        raise UserError(f"Unknown format(s): {', '.join(sorted(bad))}. Choose from: {', '.join(FORMATS)}, all")
    return wanted


def _origin(s: Settings) -> Point:
    if not s.origin:
        raise UserError("No origin given. Pass a ZIP, 'lat,lon' or 'City, ST', or set origin in hpsa-finder.toml.")
    try:
        return resolve_origin(s.origin)
    except ValueError as exc:
        raise UserError(str(exc)) from exc


def cmd_search(args) -> int:
    s = _settings(args)
    origin = _origin(s)
    disc = DISCIPLINES[s.discipline]
    fmts = _formats(args.format)
    kw = _cache_kw(args, s)

    raw = hrsa.read_csv(hrsa.hpsa_file(disc, args.hpsa_csv, **kw))
    filtered, c = hrsa.filter_hpsas(
        raw,
        disc,
        min_score=s.min_score,
        include_proposed_withdrawal=s.include_proposed_withdrawal,
        states=s.states,
        designation_types=s.designation_types,
        rural_only=s.rural_only,
    )
    opts = SearchOptions(origin, s.preferred_miles, s.max_miles, s.profession or disc.default_profession)
    hpsas = rank_hpsas(filtered, c, opts)

    sites = None
    if not args.no_sites and c["bhcmis"] and len(hpsas):
        site_rows = hrsa.active_sites(hrsa.sites_file(args.sites_csv, **kw))
        sites = expand_sites(filtered, raw, c, site_rows, opts)

    today = datetime.date.today()
    previous, previous_label, run_label = None, "", today.isoformat()
    if args.report_dir:
        run_label = today.strftime("%Y-%m")
        out_dir = Path(args.report_dir) / run_label
        earlier = sorted(p for p in Path(args.report_dir).glob("*/hpsa_ranked.csv") if p.parent != out_dir)
        if earlier:
            previous, previous_label = pd.read_csv(earlier[-1], dtype=str), earlier[-1].parent.name
    else:
        out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "tool": f"hpsa-finder {__version__}",
        "run_date": today.isoformat(),
        "run_label": run_label,
        "origin": {"query": s.origin, "label": origin.label, "lat": origin.lat, "lon": origin.lon},
        "discipline": disc.label,
        "discipline_code": disc.code,
        "min_score": s.min_score,
        "preferred_miles": s.preferred_miles,
        "max_miles": s.max_miles,
        "states": s.states,
        "designation_types": s.designation_types,
        "rural_only": s.rural_only,
        "include_proposed_withdrawal": s.include_proposed_withdrawal,
        "hpsa_count": len(hpsas),
        "clinic_site_count": 0 if sites is None else len(sites),
    }
    written = []
    table = hpsas.drop(columns=[x for x in ("Lat", "Lon") if x in hpsas.columns])
    tag = f"{disc.label} {s.min_score:g}+"
    if "xlsx" in fmts:
        tabs = ([(f"Clinic sites {tag}"[:31], sites)] if sites is not None and len(sites) else []) + [
            (f"HPSAs {tag}"[:31], table)
        ]
        output.write_excel(out_dir / "hpsa_ranked.xlsx", tabs)
        written.append("hpsa_ranked.xlsx")
    if "csv" in fmts or args.report_dir:
        table.to_csv(out_dir / "hpsa_ranked.csv", index=False)
        written.append("hpsa_ranked.csv")
        if sites is not None and len(sites):
            sites.to_csv(out_dir / "hpsa_ranked_clinic_sites.csv", index=False)
            written.append("hpsa_ranked_clinic_sites.csv")
    if "json" in fmts:
        output.write_json(out_dir / "hpsa_ranked.json", meta, table, sites)
        written.append("hpsa_ranked.json")
    if "geojson" in fmts:
        output.write_geojson(out_dir / "hpsa_ranked.geojson", hpsas, c)
        written.append("hpsa_ranked.geojson")
    if "map" in fmts:
        output.write_map(out_dir / "hpsa_map.html", hpsas, c, meta)
        written.append("hpsa_map.html")
    if "summary" in fmts or args.report_dir:
        text = output.summary_markdown(meta, hpsas, sites, c, previous, previous_label)
        (out_dir / "summary.md").write_text(text, encoding="utf-8")
        written.append("summary.md")
    (out_dir / META_FILE).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    if not args.quiet:
        print(f"{len(hpsas):,} {disc.label} HPSAs with score >= {s.min_score:g}, measured from {origin.label}")
        if sites is not None:
            print(f"{len(sites):,} health center clinic sites in those HPSAs")
        cols = [x for x in (MILES, c["score"], c["name"], c["city"], c["state"]) if x and x in hpsas.columns]
        if len(hpsas) and args.top > 0:
            print(hpsas.head(args.top)[cols].to_string(index=False))
        print(f"Wrote {', '.join(written)} to {out_dir}/")
    return 0


def cmd_report(args) -> int:
    from hpsa_finder import ranking
    from hpsa_finder.report import render_pdf

    run_dir = Path(args.run_dir)
    meta_path = run_dir / META_FILE
    if not meta_path.exists():
        raise UserError(f"{meta_path} not found. Run 'hpsa-finder search' first and pass its output folder.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    s = _settings(args)
    disc = DISCIPLINES[meta["discipline_code"]]
    origin = Point(meta["origin"]["lat"], meta["origin"]["lon"], meta["origin"]["label"])
    pref = meta["preferred_miles"]
    kw = _cache_kw(args, s)

    openings_path = Path(args.openings) if args.openings else run_dir / "openings.csv"
    if args.openings and not openings_path.exists():
        raise UserError(f"Openings file not found: {openings_path}")
    openings = ranking.read_openings(openings_path) if openings_path.exists() else []

    profiles = {}
    candidates = (
        [Path(args.profiles)] if args.profiles else [run_dir / "employer_profiles.json", Path("employer_profiles.json")]
    )
    for p in candidates:
        if p.exists():
            profiles = json.loads(p.read_text(encoding="utf-8"))
            break
    else:
        if args.profiles:
            raise UserError(f"Profiles file not found: {args.profiles}")

    cs_path = run_dir / "hpsa_ranked_clinic_sites.csv"
    clinic_sites = pd.read_csv(cs_path, dtype=str) if cs_path.exists() else None

    hpsa = site_rows = None
    if openings:  # the raw files are only needed to score openings
        hpsa = ranking.load_designated(hrsa.read_csv(hrsa.hpsa_file(disc, args.hpsa_csv, **kw)), disc)
        site_rows = hrsa.active_sites(hrsa.sites_file(args.sites_csv, **kw))

    locs = ranking.build_locations(
        origin=origin,
        openings=openings,
        clinic_sites=clinic_sites,
        profiles=profiles,
        hpsa=hpsa,
        sites=site_rows,
        weights=s.weights,
        max_miles=s.report_max_miles,
        preferred_miles=pref,
        credential=s.credential,
        max_score=disc.max_score,
    )
    if not locs:
        raise UserError("Nothing to rank: no openings.csv and no clinic sites within range in this run folder.")

    n_open = sum(x["opening"] for x in locs)
    summary = [
        f"{meta['hpsa_count']:,} {disc.label} HPSAs with score {meta['min_score']:g}+.",
        f"{len(locs)} locations ranked: {n_open} job openings and {len(locs) - n_open} health center clinic "
        f"entries within {s.report_max_miles:g} miles.",
    ]
    if s.credential and n_open:
        n_cred = sum(x["opening"] and str(x["credential_status"]).lower().startswith("yes") for x in locs)
        summary.append(f"{n_cred} of the openings say {s.credential} is accepted.")
    top = [x for x in locs if x["opening"] and (x["hpsa_score"] or 0) >= meta["min_score"]]
    summary.append(f"Openings inside a {meta['min_score']:g}+ HPSA: {len(top)}.")

    out_pdf = Path(args.out) if args.out else run_dir / "hpsa_location_report.pdf"
    title = f"{disc.label} location report, {meta['run_label']}"
    render_pdf(
        locs,
        out_pdf,
        title=title,
        subtitle=f"HPSA clinic sites and job openings ranked for {origin.label}.",
        summary_lines=summary,
        weights=s.weights,
        preferred_miles=pref,
        credential=s.credential,
        footer_text=f"{title}, {origin.label}",
    )
    ranking.locations_frame(locs).to_csv(run_dir / "location_ranking.csv", index=False)
    if not args.quiet:
        print(f"Wrote {out_pdf} and {run_dir / 'location_ranking.csv'} ({len(locs)} locations)")
        for x in locs[:10]:
            print(f"{x['total']:5.1f}  {x['miles'] if x['miles'] is not None else '?':>6}  {x['name']}")
    return 0


def cmd_cache(args) -> int:
    cache = Path(args.cache_dir) if args.cache_dir else hrsa.DEFAULT_CACHE_DIR
    if args.action == "clear":
        if cache.exists():
            shutil.rmtree(cache)
        print(f"Cleared {cache}")
        return 0
    print(f"Cache folder: {cache}")
    files = sorted(cache.glob("*.csv")) if cache.exists() else []
    if not files:
        print("(empty)")
    for f in files:
        st = f.stat()
        when = datetime.datetime.fromtimestamp(st.st_mtime)
        print(f"  {f.name}  {st.st_size / 1e6:.1f} MB  downloaded {when:%Y-%m-%d %H:%M}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return {"search": cmd_search, "report": cmd_report, "cache": cmd_cache}[args.command](args)
    except UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
