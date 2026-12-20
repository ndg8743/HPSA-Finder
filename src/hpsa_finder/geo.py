"""Locations and straight-line distances, using ZIP centroids from the offline ``zipcodes`` package."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import cache

import zipcodes

EARTH_RADIUS_MILES = 3958.8


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float
    label: str = ""


def haversine_miles(a: Point | tuple, b: Point | tuple) -> float:
    """Great-circle distance in miles between two (lat, lon) points."""
    lat1, lon1 = (a.lat, a.lon) if isinstance(a, Point) else a
    lat2, lon2 = (b.lat, b.lon) if isinstance(b, Point) else b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


@cache
def zip_point(zip_code) -> Point | None:
    """Centroid of a 5-digit ZIP code, or None if it is unknown."""
    z = str(zip_code or "").strip()[:5]
    if len(z) != 5 or not z.isdigit():
        return None
    try:
        match = zipcodes.matching(z)
    except (ValueError, TypeError):
        return None
    if match and match[0].get("lat"):
        m = match[0]
        return Point(float(m["lat"]), float(m["long"]), f"{m['city']}, {m['state']} {z}")
    return None


def _mean_point(rows, label: str) -> Point | None:
    pts = [(float(r["lat"]), float(r["long"])) for r in rows if r.get("lat")]
    if not pts:
        return None
    return Point(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), label)


@cache
def county_point(county, state) -> Point | None:
    """Rough county centre: the mean of the county's ZIP centroids."""
    name = str(county or "").split(",")[0].strip()
    state = str(state or "").strip().upper()
    if not name or not state:
        return None
    candidates = [name] if name.lower().endswith(("county", "parish", "borough")) else [f"{name} County", name]
    for c in candidates:
        try:
            rows = zipcodes.filter_by(county=c, state=state)
        except (ValueError, TypeError):
            rows = []
        p = _mean_point(rows, f"{c}, {state}")
        if p:
            return p
    return None


@cache
def city_point(city, state) -> tuple[Point | None, str]:
    """Centre and county of a city, from its ZIP centroids. Returns (None, "") if unknown."""
    state = str(state or "").strip().upper()
    for c in {str(city).strip().title(), str(city).strip()}:
        try:
            rows = [r for r in zipcodes.filter_by(city=c, state=state) if r.get("lat")]
        except (ValueError, TypeError):
            rows = []
        if rows:
            return _mean_point(rows, f"{c}, {state}"), rows[0].get("county", "")
    return None, ""


_LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
_CITY_STATE = re.compile(r"^\s*(.+?)\s*,\s*([A-Za-z]{2})\s*$")


def resolve_origin(text: str) -> Point:
    """Turn a ZIP code, "lat,lon" pair or "City, ST" into a Point. Raises ValueError if it can't."""
    text = str(text or "").strip()
    p = zip_point(text)
    if p:
        return p
    m = _LATLON.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Latitude/longitude out of range: {text}")
        return Point(lat, lon, f"{lat:.4f}, {lon:.4f}")
    m = _CITY_STATE.match(text)
    if m:
        p, _ = city_point(m.group(1), m.group(2))
        if p:
            return p
    raise ValueError(f"Could not locate '{text}'. Use a 5-digit ZIP, 'lat,lon', or 'City, ST'.")
