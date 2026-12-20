"""Write search results: Excel, CSV, JSON, GeoJSON, an HTML map and a Markdown summary."""

from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd

from hpsa_finder.constants import SETTING_COL
from hpsa_finder.finder import MILES, PREFERRED
from hpsa_finder.hrsa import ColumnMap


def write_excel(path: Path, tabs: list[tuple[str, pd.DataFrame]]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, frame in tabs:
            frame.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            ws.freeze_panes = "A2"
            if frame.shape[1]:
                ws.auto_filter.ref = ws.dimensions
            for cells in ws.columns:
                width = max(len(str(cell.value or "")) for cell in cells[:200])
                ws.column_dimensions[cells[0].column_letter].width = min(max(10, width + 2), 50)


def _records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records"))


def write_json(path: Path, meta: dict, hpsas: pd.DataFrame, sites: pd.DataFrame | None) -> None:
    doc = {"meta": meta, "hpsas": _records(hpsas), "clinic_sites": _records(sites) if sites is not None else []}
    Path(path).write_text(json.dumps(doc, indent=2), encoding="utf-8")


def to_geojson(hpsas: pd.DataFrame, c: ColumnMap) -> dict:
    feats = []
    if {"Lat", "Lon"} <= set(hpsas.columns):
        located = hpsas[hpsas["Lat"].notna() & hpsas["Lon"].notna()]
        for rec, lat, lon in zip(
            _records(located.drop(columns=["Lat", "Lon"])), located["Lat"], located["Lon"], strict=False
        ):
            feats.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [float(lon), float(lat)]},
                    "properties": rec,
                }
            )
    return {"type": "FeatureCollection", "features": feats}


def write_geojson(path: Path, hpsas: pd.DataFrame, c: ColumnMap) -> None:
    Path(path).write_text(json.dumps(to_geojson(hpsas, c)), encoding="utf-8")


_MAP_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>__TITLE__</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#map{height:100%;margin:0}body{font:14px system-ui,sans-serif}
.legend{background:#fff;padding:8px 10px;border-radius:6px;box-shadow:0 1px 4px #0004}</style></head>
<body><div id="map"></div><script>
const origin = __ORIGIN__, data = __DATA__, nameCol = __NAME__, scoreCol = __SCORE__, pref = __PREF__;
const map = L.map('map').setView([origin.lat, origin.lon], 8);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  {maxZoom: 18, attribution: '&copy; OpenStreetMap contributors'}).addTo(map);
L.marker([origin.lat, origin.lon]).addTo(map).bindPopup('Search origin: ' + origin.label);
L.circle([origin.lat, origin.lon], {radius: pref * 1609.34, color: '#1d4e89', fill: false, weight: 1}).addTo(map);
const esc = s => String(s ?? '').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
L.geoJSON(data, {
  pointToLayer: (f, ll) => L.circleMarker(ll, {radius: 6, weight: 1, color: '#333',
    fillColor: f.properties.Preferred === 'YES' ? '#1e7b4a' : '#b03a2e', fillOpacity: 0.8}),
  onEachFeature: (f, layer) => { const p = f.properties;
    layer.bindPopup('<b>' + esc(p[nameCol]) + '</b><br>Score ' + esc(p[scoreCol]) + ', ' + esc(p.Miles) + ' mi'); }
}).addTo(map);
const legend = L.control({position: 'bottomleft'});
legend.onAdd = () => { const d = L.DomUtil.create('div', 'legend');
  d.innerHTML = '<span style="color:#1e7b4a">&#9679;</span> within ' + pref +
    ' mi &nbsp; <span style="color:#b03a2e">&#9679;</span> farther'; return d; };
legend.addTo(map);
</script></body></html>
"""


def write_map(path: Path, hpsas: pd.DataFrame, c: ColumnMap, meta: dict) -> None:
    """A self-contained Leaflet map (map tiles and Leaflet itself load from the internet when opened)."""

    def js(value) -> str:
        return json.dumps(value).replace("</", "<\\/")

    o = meta["origin"]
    page = (
        _MAP_TEMPLATE.replace("__TITLE__", html.escape(f"{meta['discipline']} HPSAs near {o['label']}"))
        .replace("__ORIGIN__", js(o))
        .replace("__DATA__", js(to_geojson(hpsas, c)))
        .replace("__NAME__", js(c["name"]))
        .replace("__SCORE__", js(c["score"]))
        .replace("__PREF__", js(meta["preferred_miles"]))
    )
    Path(path).write_text(page, encoding="utf-8")


def _md(value) -> str:
    return str("" if pd.isna(value) else value).replace("|", "/")


def _num(value) -> str:
    return "?" if pd.isna(value) else f"{value:g}"


def summary_markdown(
    meta: dict,
    hpsas: pd.DataFrame,
    sites: pd.DataFrame | None,
    c: ColumnMap,
    previous: pd.DataFrame | None = None,
    previous_label: str = "",
    rows: int = 30,
) -> str:
    pref = meta["preferred_miles"]
    lines = [
        f"# {meta['discipline']} HPSA report, {meta['run_label']}",
        "",
        f"Score {meta['min_score']:g}+, sorted by miles from {meta['origin']['label']}.",
        "",
        f"- HPSAs total: {len(hpsas):,}",
        f"- HPSAs within {pref:g} miles (by HPSA address): {int((hpsas[PREFERRED] == 'YES').sum())}",
    ]
    if sites is not None and len(sites):
        n = int((sites[PREFERRED] == "YES").sum())
        lines.append(f"- Health center clinic sites in a qualifying HPSA within {pref:g} miles: {n}")
    lines.append("")
    if previous is not None and c["id"] in previous.columns:
        old_ids, new_ids = set(previous[c["id"]].astype(str)), set(hpsas[c["id"]].astype(str))
        added = hpsas[hpsas[c["id"]].astype(str).isin(new_ids - old_ids)]
        dropped = previous[previous[c["id"]].astype(str).isin(old_ids - new_ids)]
        lines += [f"## Changes since {previous_label}", "", f"- New: {len(added)}", f"- Dropped: {len(dropped)}", ""]
        for _, r in added.head(rows).iterrows():
            lines.append(
                f"- NEW {_num(r[MILES])} mi, score {_num(r[c['score']])}: {_md(r.get(c['name']))} "
                f"({_md(r.get(c['city']))}, {_md(r.get(c['state']))})"
            )
        for _, r in dropped.head(rows).iterrows():
            lines.append(f"- DROPPED {_md(r.get(c['name'], r[c['id']]))}")
        lines.append("")
    if sites is not None and len(sites):
        lines += [
            f"## Nearest {rows} clinic sites (health center HPSAs)",
            "",
            "| Miles | Score | Health center | Site | City | Setting |",
            "|---|---|---|---|---|---|",
        ]
        for _, r in sites.head(rows).iterrows():
            lines.append(
                f"| {_num(r[MILES])} | {_num(r[c['score']])} | {_md(r.get(c['name']))} | {_md(r.get('Site Name'))} | "
                f"{_md(r.get('Site City'))}, {_md(r.get('Site State Abbreviation'))} | {_md(r.get(SETTING_COL))} |"
            )
        lines.append("")
    lines += [
        f"## Nearest {rows} HPSAs (by HPSA address)",
        "",
        "| Miles | Score | HPSA | City | State |",
        "|---|---|---|---|---|",
    ]
    for _, r in hpsas.head(rows).iterrows():
        lines.append(
            f"| {_num(r[MILES])} | {_num(r[c['score']])} | {_md(r.get(c['name']))} | "
            f"{_md(r.get(c['city']))} | {_md(r.get(c['state']))} |"
        )
    return "\n".join(lines) + "\n"
