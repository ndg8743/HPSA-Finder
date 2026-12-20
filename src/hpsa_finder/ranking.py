"""Combine clinic sites, job openings and employer research into one scored list of locations."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from hpsa_finder.config import Weights
from hpsa_finder.constants import BHCMIS_COL, NHSC_PRIORITY_SCORE, SETTING_COL, Discipline
from hpsa_finder.finder import MILES
from hpsa_finder.geo import Point, city_point, haversine_miles
from hpsa_finder.hrsa import column_map

_STOP = {"inc", "the", "of", "and", "fqhc", "llc", "pc", "incorporated", "corp"}
_FACILITY_TYPES = "Health Center|Clinic|Correctional|Indian|Facility"

OPENING_ALIASES = {
    "title": ("title", "job title"),
    "employer": ("employer", "organization"),
    "city": ("city",),
    "state": ("state",),
    "credential": ("credential_accepted", "do_accepted", "credential"),
    "url": ("posting_url", "url", "link"),
    "miles": ("miles",),
}


def norm(s) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", str(s).lower())


def profile_for(name: str, profiles: dict) -> tuple[str | None, dict]:
    """Employer profile whose key appears in the employer name (case and punctuation ignored)."""
    n = " ".join(norm(name).split())
    for key, value in profiles.items():
        k = " ".join(norm(key).split())
        if not key.startswith("_") and k and k in n:
            return key, value
    return None, {}


def load_designated(raw: pd.DataFrame, discipline: Discipline) -> pd.DataFrame:
    """All designated HPSAs of a discipline (any score), for scoring openings."""
    c = column_map(raw)
    h = raw
    if c["status"]:
        h = h[h[c["status"]].eq("Designated")]
    if c["discipline"]:
        h = h[h[c["discipline"]].str.contains(discipline.class_match, case=False, na=False)]
    h = h.copy()
    h["score"] = pd.to_numeric(h[c["score"]], errors="coerce")
    return h


def hpsa_for_opening(employer: str, city: str, state: str, hpsa: pd.DataFrame, sites: pd.DataFrame | None):
    """Best HPSA evidence for an opening.

    First the employer's own health center (a facility HPSA covers all its sites); otherwise the
    highest-scoring area HPSA in the opening's county. Returns {"score", "hpsa", "basis"}.
    """
    c = column_map(hpsa)
    out = {"score": None, "hpsa": "", "basis": ""}
    _, county = city_point(city, state)
    if sites is not None and len(sites) and c["bhcmis"] and "Health Center Name" in sites.columns:
        s = sites[sites["Site City"].str.upper().eq(str(city).upper()) & sites["Site State Abbreviation"].eq(state)]
        emp = {w for w in norm(re.sub(r"\(.*?\)", "", employer)).split() if w not in _STOP}
        if emp and len(s):
            overlap = s["Health Center Name"].map(lambda n: len(emp & set(norm(n).split())) / len(emp))
            s = s[overlap.ge(0.75)]
            fac = hpsa[hpsa[c["bhcmis"]].isin(set(s[BHCMIS_COL]))]
            if len(fac):
                best = fac.sort_values("score", ascending=False).iloc[0]
                out = {"score": float(best["score"]), "hpsa": best[c["name"]], "basis": "facility HPSA (employer)"}
    if out["score"] is None and county and c["county"] and c["state"]:
        short = re.sub(r"\s+(County|Parish|Borough)$", "", county)
        area = hpsa[
            hpsa[c["state"]].eq(state) & hpsa[c["county"]].fillna("").str.contains(short, case=False, regex=False)
        ]
        if c["type"]:
            area = area[~area[c["type"]].fillna("").str.contains(_FACILITY_TYPES, case=False)]
        if len(area):
            best = area.sort_values("score", ascending=False).iloc[0]
            out = {
                "score": float(best["score"]),
                "hpsa": best[c["name"]],
                "basis": f"area HPSA in {county}; the exact census tract was not checked",
            }
    return out


def _credential_state(text: str) -> str:
    t = str(text).strip().lower()
    if t.startswith("yes"):
        return "yes"
    if not t or "not stated" in t or "not checked" in t or "unknown" in t:
        return "unknown"
    return "no"


def score_location(loc: dict, prof: dict, w: Weights, max_score: int = 25) -> tuple[float, dict]:
    """Total points and the per-factor breakdown for one location."""
    pts = {}
    # A facility HPSA belongs to the employer's own clinic. An area HPSA helps only if the practice
    # is an NHSC-approved site serving that population, so it earns half credit.
    credit = 0.5 if str(loc["hpsa_basis"]).startswith("area") else 1.0
    pts["HPSA score"] = w.hpsa * credit * min(loc["hpsa_score"] or 0, max_score) / max_score
    m = loc["miles"]
    pts["Distance"] = w.distance * max(0.0, 1 - m / w.distance_zero_at) if m is not None else 0
    r = prof.get("rating")
    pts["Employee rating"] = w.rating * ((float(r) - 1) / 4 if r else 0.5)
    op = 0.0
    if loc["opening"]:
        op = w.opening * 0.5
        op += w.opening * {"yes": 0.5, "unknown": 0.2, "no": 0.0}[_credential_state(loc["credential_status"])]
    pts["Job opening"] = op
    setting = str(loc["setting"]).lower()
    factor = 1 if "freestanding" in setting or "office" in setting else 0.4 if "school" in setting else 0.6
    pts["Setting"] = w.setting * factor
    if prof.get("role_penalty"):
        pts["Role fit"] = -float(prof["role_penalty"])
    flags = len(prof.get("red_flags", []))
    pts["Red flags"] = -min(w.red_flag_max, w.red_flag_penalty * flags)
    return round(sum(pts.values()), 1), {k: round(v, 1) for k, v in pts.items()}


def pros_cons(loc: dict, prof: dict, pref_miles: float, credential: str | None, origin_label: str):
    pros, cons = [], []
    s, m = loc["hpsa_score"], loc["miles"]
    if s is not None and s >= NHSC_PRIORITY_SCORE:
        pros.append(f"HPSA score {s:g}: top-priority shortage area for NHSC loan repayment")
    elif s is not None:
        cons.append(f"HPSA score {s:g} is below {NHSC_PRIORITY_SCORE} ({loc['hpsa_basis']})")
    else:
        cons.append("Not in a known HPSA for this discipline")
    if s is not None and str(loc["hpsa_basis"]).startswith("area"):
        cons.append("Area HPSA only: counts for loan repayment only if the practice is an NHSC-approved site")
    if m is not None and m <= pref_miles:
        pros.append(f"{m:g} miles from {origin_label}, within the {pref_miles:g}-mile preferred radius")
    elif m is not None:
        cons.append(f"{m:g} miles from {origin_label}, outside the {pref_miles:g}-mile preferred radius")
    if loc["opening"]:
        if credential:
            state = _credential_state(loc["credential_status"])
            if state == "yes":
                pros.append(f"Posting accepts {credential}")
            else:
                cons.append(f"{credential} acceptance: {loc['credential_status'] or 'Not stated'}")
    else:
        cons.append("No job opening listed")
    if "school" in str(loc["setting"]).lower():
        cons.append("School-based clinic: mostly pediatric and adolescent patients")
    seen = set()
    dedupe = lambda xs: [x for x in xs if not (x in seen or seen.add(x))]  # noqa: E731
    return dedupe(pros + prof.get("pros", [])), dedupe(cons + prof.get("cons", []))


def read_openings(path: Path | str) -> list[dict]:
    """Read openings.csv into dicts with the keys in OPENING_ALIASES (missing values are '')."""
    df = pd.read_csv(path, dtype=str).fillna("")
    cols = {col.lower().strip(): col for col in df.columns}
    for col in list(cols):  # legacy "miles_from_<zip>" columns
        if col.startswith("miles"):
            cols.setdefault("miles", cols[col])
    rows = []
    for _, r in df.iterrows():
        row = {}
        for key, names in OPENING_ALIASES.items():
            row[key] = next((str(r[cols[n]]).strip() for n in names if n in cols and str(r[cols[n]]).strip()), "")
        row["state"] = row["state"].upper()
        if row["employer"] or row["title"]:
            rows.append(row)
    return rows


def build_locations(
    *,
    origin: Point,
    openings: list[dict],
    clinic_sites: pd.DataFrame | None,
    profiles: dict,
    hpsa: pd.DataFrame | None,
    sites: pd.DataFrame | None,
    weights: Weights,
    max_miles: float = 100,
    preferred_miles: float = 50,
    credential: str | None = None,
    max_score: int = 25,
) -> list[dict]:
    """Scored locations, best first: every opening, plus clinic sites within max_miles."""
    locs = []
    for o in openings:
        ev = {"score": None, "hpsa": "", "basis": ""}
        if hpsa is not None:
            ev = hpsa_for_opening(o["employer"], o["city"], o["state"], hpsa, sites)
        centre, _ = city_point(o["city"], o["state"])
        miles = round(haversine_miles(origin, centre), 1) if centre else None
        if miles is None:
            try:
                miles = float(o["miles"])
            except ValueError:
                miles = None
        locs.append(
            {
                "name": f"{o['employer']}: {o['title']}".strip(": "),
                "employer": o["employer"],
                "place": f"{o['city']}, {o['state']}".strip(", "),
                "miles": miles,
                "hpsa_score": ev["score"],
                "hpsa_name": ev["hpsa"],
                "hpsa_basis": ev["basis"],
                "opening": True,
                "credential_status": o["credential"] or "Not stated",
                "url": o["url"],
                "setting": "Office",
                "kind": "Opening",
            }
        )
    if clinic_sites is not None and len(clinic_sites):
        cs = clinic_sites.fillna("").copy()
        c = column_map(cs)
        cs["_miles"] = pd.to_numeric(cs[MILES], errors="coerce")
        cs = cs[cs["_miles"].le(max_miles)]
        cs["_score"] = pd.to_numeric(cs[c["score"]], errors="coerce")
        setting = cs[SETTING_COL] if SETTING_COL in cs.columns else pd.Series("", index=cs.index)
        school = setting.str.contains("School", case=False)
        base = {"hpsa_basis": "facility HPSA", "opening": False, "credential_status": ""}
        for (_, r), st in zip(cs[~school].iterrows(), setting[~school], strict=False):
            zip5 = str(r.get("Site Postal Code", ""))[:5]
            locs.append(
                {
                    **base,
                    "name": f"{str(r[c['name']]).title()}: {r.get('Site Name', '')}",
                    "employer": r[c["name"]],
                    "place": f"{r.get('Site City', '')}, {r.get('Site State Abbreviation', '')}",
                    "miles": float(r["_miles"]),
                    "hpsa_score": float(r["_score"]),
                    "hpsa_name": r[c["name"]],
                    "url": r.get("Site Web Address", ""),
                    "setting": st or "Freestanding",
                    "kind": "Clinic site",
                    "address": f"{r.get('Site Address', '')}, {r.get('Site City', '')}, "
                    f"{r.get('Site State Abbreviation', '')} {zip5}",
                    "phone": r.get("Site Telephone Number", ""),
                }
            )
        # School-based sites are grouped into one entry per organization and city.
        for (org, city, st), grp in cs[school].groupby([c["name"], "Site City", "Site State Abbreviation"]):
            n = len(grp)
            locs.append(
                {
                    **base,
                    "name": f"{org.title()}: {n} school-based site{'s' if n > 1 else ''} in {city.title()}",
                    "employer": org,
                    "place": f"{city}, {st}",
                    "miles": float(grp["_miles"].min()),
                    "hpsa_score": float(grp["_score"].max()),
                    "hpsa_name": org,
                    "url": grp["Site Web Address"].iloc[0] if "Site Web Address" in grp else "",
                    "setting": "Co-located with School",
                    "kind": "Clinic sites",
                    "address": "; ".join(grp["Site Name"].head(6)) + (" ..." if n > 6 else ""),
                }
            )
    label = origin.label or "the search origin"
    for loc in locs:
        key, prof = profile_for(loc["employer"], profiles)
        loc["profile_key"] = key
        loc["rating"] = prof.get("rating")
        loc["rating_source"] = prof.get("rating_source", "Not researched")
        loc["red_flags"] = list(prof.get("red_flags", []))
        loc["sources"] = list(prof.get("sources", []))
        loc["total"], loc["points"] = score_location(loc, prof, weights, max_score)
        loc["pros"], loc["cons"] = pros_cons(loc, prof, preferred_miles, credential, label)
    locs.sort(key=lambda x: (-x["total"], x["miles"] if x["miles"] is not None else 1e9))
    return locs


def locations_frame(locs: list[dict]) -> pd.DataFrame:
    rows = []
    for loc in locs:
        row = {k: v for k, v in loc.items() if k not in ("points", "pros", "cons", "red_flags", "sources")}
        row["pros"] = " | ".join(loc["pros"])
        row["cons"] = " | ".join(loc["cons"])
        row["red_flags"] = " | ".join(loc["red_flags"])
        row.update({f"pts {k}": v for k, v in loc["points"].items()})
        rows.append(row)
    return pd.DataFrame(rows)
