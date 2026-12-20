"""Render the ranked location list as a PDF."""

from __future__ import annotations

import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from hpsa_finder.config import Weights
from hpsa_finder.constants import NHSC_PRIORITY_SCORE

TABLE_ROWS, DETAIL_ROWS = 60, 30

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#616e7c")
ACCENT = colors.HexColor("#1d4e89")
BAD = colors.HexColor("#b03a2e")
BAND = colors.HexColor("#eef2f7")
LINE = colors.HexColor("#d3dae3")
HIGHLIGHT = colors.HexColor("#dff3e6")


def esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _link(url: str) -> str:
    href = url if url.startswith("http") else "https://" + url
    return f"<link href='{esc(href)}' color='#1d4e89'>{esc(url[:70])}</link>"


def render_pdf(
    locs: list[dict],
    out_pdf: Path | str,
    *,
    title: str,
    subtitle: str,
    summary_lines: list[str],
    weights: Weights,
    preferred_miles: float = 50,
    credential: str | None = None,
    footer_text: str = "",
) -> None:
    w = weights
    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Title"], fontSize=22, leading=26, textColor=INK, alignment=TA_LEFT)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=14, leading=18, textColor=ACCENT, spaceBefore=10)
    H3 = ParagraphStyle("H3", parent=ss["Heading3"], fontSize=11.5, leading=14, textColor=INK, spaceAfter=2)
    B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=9.2, leading=12, textColor=INK)
    S = ParagraphStyle("S", parent=B, fontSize=8, leading=10, textColor=MUTED)
    C = ParagraphStyle("C", parent=B, fontSize=8, leading=9.6)

    story = [
        Paragraph(esc(title), H1),
        Paragraph(f"{esc(subtitle)} Generated {datetime.date.today():%B %d, %Y}.", S),
        Spacer(1, 10),
        Paragraph("Summary", H2),
    ]
    story += [Paragraph("&bull; " + esc(line), B) for line in summary_lines]
    if locs:
        story += [Spacer(1, 6), Paragraph("<b>Top picks</b>", B)]
        for i, loc in enumerate(locs[:3], 1):
            first_pro = esc(loc["pros"][0]) if loc["pros"] else ""
            story.append(
                Paragraph(
                    f"{i}. <b>{esc(loc['name'])}</b> ({esc(loc['place'])}), {loc['total']:g} points. {first_pro}", B
                )
            )

    cred = f"half more if it says {esc(credential)} is accepted" if credential else "half more when the posting fits"
    story.append(Paragraph("How locations are ranked", H2))
    story.append(
        Paragraph(
            f"Each location gets up to 100 points: HPSA score {w.hpsa:g} ({NHSC_PRIORITY_SCORE}+ earns top NHSC loan "
            f"repayment priority), distance {w.distance:g} (full at 0 miles, none at {w.distance_zero_at:g}), job "
            f"opening {w.opening:g} (half for a posting, {cred}), employee rating {w.rating:g} (neutral if unknown), "
            f"and setting {w.setting:g} (freestanding clinic over school-based). Each red flag subtracts "
            f"{w.red_flag_penalty:g}, up to {w.red_flag_max:g}. An area HPSA (the county, not the employer's own "
            f"clinic) earns half the HPSA points. Under {preferred_miles:g} miles is marked preferred, but nothing "
            f"is excluded.",
            B,
        )
    )

    story.append(Paragraph("Ranking", H2))
    rows = [["#", "Location", "Miles", "HPSA", "Rating", "Opening", "Flags", "Points"]]
    shown = locs[:TABLE_ROWS]
    for i, loc in enumerate(shown, 1):
        accepted = str(loc["credential_status"]).lower().startswith("yes")
        opening = (f"{credential} yes" if credential and accepted else "yes") if loc["opening"] else "none"
        rows.append(
            [
                str(i),
                Paragraph(f"<b>{esc(loc['name'])}</b><br/><font color='#616e7c'>{esc(loc['place'])}</font>", C),
                f"{loc['miles']:g}" if loc["miles"] is not None else "?",
                f"{loc['hpsa_score']:g}" if loc["hpsa_score"] is not None else "none",
                f"{float(loc['rating']):g}" if loc["rating"] else "n/a",
                opening,
                str(len(loc["red_flags"])),
                f"{loc['total']:g}",
            ]
        )
    widths = [0.3, 3.15, 0.55, 0.5, 0.55, 0.65, 0.45, 0.6]
    table = Table(rows, colWidths=[x * inch for x in widths], repeatRows=1)
    style = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 0), (-1, -1), "CENTER"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for i, loc in enumerate(shown, 1):
        if loc["miles"] is not None and loc["miles"] <= preferred_miles:
            style.append(("BACKGROUND", (2, i), (2, i), HIGHLIGHT))
        if loc["hpsa_score"] is not None and loc["hpsa_score"] >= NHSC_PRIORITY_SCORE:
            style.append(("BACKGROUND", (3, i), (3, i), HIGHLIGHT))
        if loc["red_flags"]:
            style.append(("TEXTCOLOR", (6, i), (6, i), BAD))
    table.setStyle(TableStyle(style))
    more = ""
    if len(locs) > TABLE_ROWS:
        more = f" The table shows the top {TABLE_ROWS} of {len(locs)}; all of them are in location_ranking.csv."
    legend = f"Green: within the preferred radius, or HPSA score {NHSC_PRIORITY_SCORE}+." + more
    story += [table, Paragraph(legend, S), PageBreak()]

    story.append(Paragraph("Location details", H2))
    story.append(Paragraph(f"The top {DETAIL_ROWS} locations, plus every job opening further down the list.", S))
    for i, loc in enumerate(locs, 1):
        if i > DETAIL_ROWS and not loc["opening"]:
            continue
        block = [Paragraph(f"{i}. {esc(loc['name'])}", H3)]
        facts = [
            f"<b>{loc['total']:g} points</b>",
            esc(loc["place"]),
            f"{loc['miles']:g} mi" if loc["miles"] is not None else "distance unknown",
            f"HPSA {loc['hpsa_score']:g}" if loc["hpsa_score"] is not None else "no HPSA",
            f"rating: {esc(loc['rating_source'])}",
        ]
        block.append(Paragraph(" &middot; ".join(facts), S))
        if loc.get("address"):
            phone = f" &middot; {esc(loc['phone'])}" if loc.get("phone") else ""
            block.append(Paragraph(esc(loc["address"]) + phone, S))
        if loc["hpsa_name"] and loc["hpsa_basis"]:
            block.append(Paragraph(f"HPSA: {esc(loc['hpsa_name'])} ({esc(loc['hpsa_basis'])})", S))
        pros = "<br/>".join("+ " + esc(p) for p in loc["pros"])
        cons = "<br/>".join("- " + esc(x) for x in loc["cons"])
        pc = Table(
            [
                [
                    Paragraph("<font color='#1e7b4a'><b>Pros</b></font><br/>" + pros, C),
                    Paragraph("<font color='#b03a2e'><b>Cons</b></font><br/>" + cons, C),
                ]
            ],
            colWidths=[3.45 * inch, 3.45 * inch],
        )
        pc.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, -1), BAND),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        block += [Spacer(1, 3), pc]
        if loc["red_flags"]:
            flags = "; ".join(esc(f) for f in loc["red_flags"])
            block.append(Paragraph("<font color='#b03a2e'><b>Red flags:</b></font> " + flags, C))
        pts = ", ".join(f"{k} {v:+g}" if v < 0 else f"{k} {v:g}" for k, v in loc["points"].items())
        block.append(Paragraph(f"Points: {esc(pts)}", S))
        links = ([loc["url"]] if loc["url"] else []) + loc["sources"][:3]
        if links:
            block.append(Paragraph("Links: " + " &middot; ".join(_link(u) for u in links), S))
        block.append(Spacer(1, 10))
        story.append(KeepTogether(block))

    story.append(Paragraph("Notes and sources", H2))
    notes = [
        "HPSA data: HRSA HPSA detail file and Health Center Service Delivery Sites file (data.hrsa.gov). "
        "Health center HPSAs are scored at each clinic site.",
        "For an opening at a health center, the HPSA is that center's facility HPSA. For any other opening it is "
        "the highest area HPSA in the county, and the job may fall outside that tract.",
        "Openings, employee ratings and red flags are supplied by the user in openings.csv and the employer "
        "profiles file. Confirm details with the employer.",
        "Distances are straight-line miles, not driving distance.",
    ]
    story += [Paragraph("&bull; " + n, S) for n in notes]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(0.75 * inch, 0.5 * inch, footer_text or title)
        canvas.drawRightString(7.75 * inch, 0.5 * inch, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.75 * inch,
        title=title,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
