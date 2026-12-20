"""Distance-rank filtered HPSAs and expand health center HPSAs to their clinic sites."""

from __future__ import annotations

import math
import urllib.parse
from dataclasses import dataclass

import pandas as pd

from hpsa_finder.constants import BHCMIS_COL, SETTING_COL
from hpsa_finder.geo import Point, county_point, haversine_miles, zip_point
from hpsa_finder.hrsa import ColumnMap

MILES = "Miles"
PREFERRED = "Preferred"
LOCATION_SOURCE = "Location source"


@dataclass
class SearchOptions:
    origin: Point
    preferred_miles: float = 50
    max_miles: float | None = None
    profession: str = "primary care physician"


def _float(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or f == 0 else f


def locate_hpsa(row: pd.Series, c: ColumnMap) -> tuple[float | None, float | None, str]:
    """Best coordinates for one HPSA row: HRSA lat/long, else ZIP centroid, else county centroid."""
    lat = _float(row.get(c["lat"])) if c["lat"] else None
    lon = _float(row.get(c["lon"])) if c["lon"] else None
    if lat is not None and lon is not None:
        return lat, lon, "HRSA lat/long"
    p = zip_point(row.get(c["zip"])) if c["zip"] else None
    if p:
        return p.lat, p.lon, "ZIP centroid"
    p = county_point(row.get(c["county"]), row.get(c["state"])) if c["county"] else None
    if p:
        return p.lat, p.lon, "county centroid (approx.)"
    return None, None, "not located"


def job_links(city: str, state: str, profession: str) -> dict[str, str]:
    loc = ", ".join(x for x in (str(city or "").strip(), str(state or "").strip()) if x)
    q = urllib.parse.quote_plus
    return {
        "Indeed search": f"https://www.indeed.com/jobs?q={q(profession)}&l={q(loc)}",
        "Google jobs search": f"https://www.google.com/search?q={q(f'{profession} jobs {loc}')}&ibp=htl;jobs",
    }


def _add_distance(df: pd.DataFrame, opts: SearchOptions) -> pd.DataFrame:
    df[PREFERRED] = df[MILES].le(opts.preferred_miles).map({True: "YES", False: ""})
    if opts.max_miles is not None:
        df = df[df[MILES].le(opts.max_miles)]
    return df


def rank_hpsas(df: pd.DataFrame, c: ColumnMap, opts: SearchOptions) -> pd.DataFrame:
    """Add distance columns to filtered HPSAs and sort nearest first, then highest score."""
    df = df.copy()
    if df.empty:
        df[MILES], df[PREFERRED], df[LOCATION_SOURCE] = [], [], []
        return df
    loc = df.apply(lambda r: locate_hpsa(r, c), axis=1, result_type="expand")
    df["Lat"], df["Lon"], df[LOCATION_SOURCE] = loc[0], loc[1], loc[2]
    origin = (opts.origin.lat, opts.origin.lon)
    df[MILES] = [
        round(haversine_miles(origin, (la, lo)), 1) if pd.notna(la) and pd.notna(lo) else None
        for la, lo in zip(df["Lat"], df["Lon"], strict=False)
    ]
    df[MILES] = pd.to_numeric(df[MILES])
    df = _add_distance(df, opts)
    df = df.sort_values([MILES, c["score"]], ascending=[True, False], na_position="last")
    links = [
        job_links(r.get(c["city"]) or r.get(c["county"]) or "", r.get(c["state"]) or "", opts.profession)
        for _, r in df.iterrows()
    ]
    for key in ("Indeed search", "Google jobs search"):
        df[key] = [d[key] for d in links]
    keep = [
        MILES, PREFERRED, c["score"], c["name"], c["id"], c["type"], "HPSA Type Code",
        "HPSA Address", c["city"], c["county"], c["state"], c["zip"], "Rural Status",
        "Metropolitan Indicator", "HPSA FTE", "HPSA Designation Population", "HPSA Formal Ratio",
        "% of Population Below 100% Poverty", c["status"], "HPSA Designation Last Update Date",
        "Components", LOCATION_SOURCE, "Lat", "Lon", "Indeed search", "Google jobs search",
    ]  # fmt: skip
    return df[[k for k in dict.fromkeys(keep) if k and k in df.columns]].reset_index(drop=True)


def expand_sites(hpsas: pd.DataFrame, raw: pd.DataFrame, c: ColumnMap, sites: pd.DataFrame, opts: SearchOptions):
    """One row per active health center site whose organization holds a qualifying HPSA.

    ``hpsas`` is the filtered (one row per HPSA) frame; ``raw`` supplies the BHCMIS organization id.
    """
    if not c["bhcmis"] or BHCMIS_COL not in sites.columns:
        return pd.DataFrame()
    ids = set(hpsas[c["id"]])
    org = raw[raw[c["id"]].isin(ids)][[c["id"], c["bhcmis"]]].dropna().drop_duplicates()
    org = org[org[c["bhcmis"]].str.strip().ne("")]
    meta_cols = [x for x in (c["id"], c["name"], c["score"], c["type"]) if x]
    hc = org.merge(hpsas[meta_cols], on=c["id"], how="inner")
    out = hc.merge(sites, left_on=c["bhcmis"], right_on=BHCMIS_COL, how="inner", suffixes=("", " (site)"))
    if out.empty:
        return out
    sx, sy = "Geocoding Artifact Address Primary X Coordinate", "Geocoding Artifact Address Primary Y Coordinate"
    origin = (opts.origin.lat, opts.origin.lon)

    def miles(r):
        lat, lon = _float(r.get(sy)), _float(r.get(sx))
        if lat is None or lon is None:
            p = zip_point(r.get("Site Postal Code"))
            if not p:
                return None
            lat, lon = p.lat, p.lon
        return round(haversine_miles(origin, (lat, lon)), 1)

    out.insert(0, MILES, pd.to_numeric(out.apply(miles, axis=1)))
    out = _add_distance(out, opts)
    out = out.sort_values([MILES, c["score"]], ascending=[True, False], na_position="last")
    keep = [
        MILES, PREFERRED, c["score"], c["name"], c["id"], c["type"], "Health Center Name", "Site Name",
        "Site Address", "Site City", "Site State Abbreviation", "Site Postal Code", "Site Telephone Number",
        "Site Web Address", SETTING_COL, "Health Center Location Type Description", "Operating Hours per Week",
        BHCMIS_COL,
    ]  # fmt: skip
    return out[[k for k in dict.fromkeys(keep) if k and k in out.columns]].reset_index(drop=True)
