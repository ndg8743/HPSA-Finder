"""Download, cache, load and filter HRSA's public HPSA and health center site files."""

from __future__ import annotations

import html
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pandas as pd

from hpsa_finder import __version__
from hpsa_finder.constants import (
    BHCMIS_COL,
    SITES_FILE,
    SITES_URL,
    STATUS_DESIGNATED,
    STATUS_PROPOSED_WITHDRAWAL,
    Discipline,
)

DEFAULT_CACHE_DIR = Path(os.environ.get("HPSA_FINDER_CACHE", Path.home() / ".cache" / "hpsa-finder"))

# HRSA renames columns now and then; each logical field lists the names seen so far.
COLUMNS = {
    "id": ("HPSA ID", "HPSA Source Identification Number"),
    "name": ("HPSA Name",),
    "score": ("HPSA Score",),
    "status": ("HPSA Status",),
    "discipline": ("HPSA Discipline Class",),
    "type": ("Designation Type",),
    "lat": ("Latitude",),
    "lon": ("Longitude",),
    "zip": ("HPSA Postal Code", "Common Postal Code"),
    "city": ("HPSA City",),
    "state": ("Common State Abbreviation", "Primary State Abbreviation", "HPSA Component State Abbreviation"),
    "county": ("Common County Name", "County Equivalent Name"),
    "component": ("HPSA Component Name",),
    "bhcmis": (BHCMIS_COL,),
}


class ColumnMap(dict):
    """Logical field -> actual column name in a loaded HRSA file (None if absent)."""

    def __missing__(self, key):
        return None


def column_map(df: pd.DataFrame) -> ColumnMap:
    cmap = ColumnMap()
    for key, names in COLUMNS.items():
        cmap[key] = next((n for n in names if n in df.columns), None)
    return cmap


def download(url: str, dest: Path, *, quiet: bool = False) -> Path:
    """Download url to dest atomically."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not quiet:
        print(f"Downloading {url}", file=sys.stderr)
    req = urllib.request.Request(url, headers={"User-Agent": f"hpsa-finder/{__version__}"})
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".part")
    try:
        with urllib.request.urlopen(req, timeout=300) as resp, os.fdopen(fd, "wb") as out:
            shutil.copyfileobj(resp, out)
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return dest


def cached_file(
    url: str,
    filename: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    *,
    max_age_days: float = 7,
    refresh: bool = False,
    quiet: bool = False,
) -> Path:
    """Return a local copy of url, downloading it when missing, older than max_age_days, or refresh=True."""
    path = Path(cache_dir) / filename
    fresh = path.exists() and (time.time() - path.stat().st_mtime) < max_age_days * 86400
    if refresh or not fresh:
        download(url, path, quiet=quiet)
    elif not quiet:
        print(f"Using cached {path}", file=sys.stderr)
    return path


def hpsa_file(discipline: Discipline, local: str | None = None, **cache_kw) -> Path:
    return Path(local) if local else cached_file(discipline.url, discipline.filename, **cache_kw)


def sites_file(local: str | None = None, **cache_kw) -> Path:
    return Path(local) if local else cached_file(SITES_URL, SITES_FILE, **cache_kw)


def read_csv(path: Path | str) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, encoding_errors="replace", low_memory=False)


def filter_hpsas(
    df: pd.DataFrame,
    discipline: Discipline,
    *,
    min_score: float = 0,
    include_proposed_withdrawal: bool = False,
    states: list[str] | None = None,
    designation_types: list[str] | None = None,
    rural_only: bool = False,
) -> tuple[pd.DataFrame, ColumnMap]:
    """Keep designated HPSAs of one discipline at or above min_score, one row per HPSA.

    The HRSA file has one row per HPSA component (county, tract, facility). Rows are collapsed by
    HPSA ID and the component names are kept in a "Components" column.
    """
    c = column_map(df)
    missing = [k for k in ("id", "score") if c[k] is None]
    if missing:
        raise ValueError(f"HPSA file is missing required columns: {missing}")
    df = df.copy()
    if c["discipline"]:
        df = df[df[c["discipline"]].str.contains(discipline.class_match, case=False, na=False)]
    if c["status"]:
        ok = [STATUS_DESIGNATED] + ([STATUS_PROPOSED_WITHDRAWAL] if include_proposed_withdrawal else [])
        df = df[df[c["status"]].isin(ok)]
    df[c["score"]] = pd.to_numeric(df[c["score"]], errors="coerce")
    df = df[df[c["score"]] >= min_score]
    if states and c["state"]:
        wanted = {s.strip().upper() for s in states}
        df = df[df[c["state"]].str.upper().isin(wanted)]
    if designation_types and c["type"]:
        pattern = "|".join(designation_types)
        df = df[df[c["type"]].str.contains(pattern, case=False, na=False)]
    if rural_only and "Rural Status" in df.columns:
        df = df[df["Rural Status"].isin(["Rural", "Partially Rural"])]

    comps = None
    if c["component"]:
        comps = df.groupby(c["id"])[c["component"]].apply(lambda s: "; ".join(sorted(set(s.dropna())))[:500])
    df = df.drop_duplicates(c["id"]).copy()
    if c["name"]:
        df[c["name"]] = df[c["name"]].map(lambda v: html.unescape(v) if isinstance(v, str) else v)
    if comps is not None:
        df["Components"] = df[c["id"]].map(comps)
    return df, c


def active_sites(path: Path | str) -> pd.DataFrame:
    st = read_csv(path)
    if "Site Status Description" in st.columns:
        st = st[st["Site Status Description"].eq("Active")]
    return st
