# Outputs

## Files written by `search`

| File | Format flag | Contents |
|---|---|---|
| `hpsa_ranked.xlsx` | `xlsx` | Workbook with a clinic sites tab and an HPSAs tab, headers frozen and filterable |
| `hpsa_ranked.csv` | `csv` | One row per HPSA |
| `hpsa_ranked_clinic_sites.csv` | `csv` | One row per health center clinic site |
| `hpsa_ranked.json` | `json` | Run details, HPSAs, and clinic sites in one document |
| `hpsa_ranked.geojson` | `geojson` | HPSAs as map points, for GIS tools |
| `hpsa_map.html` | `map` | Interactive map; open it in a browser |
| `summary.md` | `summary` | Totals, changes since the last run, and the nearest 30 of each |
| `run.json` | always | The settings used for the run; `report` reads it |

In `--report-dir` mode the CSVs and summary are always written, because the next run compares against them.

All rows are sorted nearest first, then highest score.

### `hpsa_ranked.csv`

| Column | Meaning |
|---|---|
| `Miles` | Straight-line miles from the origin |
| `Preferred` | `YES` if within `--preferred-miles` |
| `HPSA Score` | HRSA's shortage score |
| `HPSA Name`, `HPSA ID` | HRSA's name and identifier |
| `Designation Type` | For example HPSA Geographic, HPSA Population, Federally Qualified Health Center, Rural Health Clinic, Correctional Facility |
| `HPSA Type Code` | HRSA's type code |
| `HPSA Address`, `HPSA City`, `Common County Name`, `Common State Abbreviation`, `HPSA Postal Code` | Location as HRSA lists it. Area HPSAs usually have no street address |
| `Rural Status`, `Metropolitan Indicator` | HRSA's rurality fields |
| `HPSA FTE` | Full-time-equivalent practitioners counted in the area |
| `HPSA Designation Population` | Population the designation covers |
| `HPSA Formal Ratio` | Population-to-provider ratio |
| `% of Population Below 100% Poverty` | Poverty rate |
| `HPSA Status` | Designated, or Proposed For Withdrawal |
| `HPSA Designation Last Update Date` | When HRSA last updated it |
| `Components` | The counties, census tracts, or facilities that make up the HPSA (first 500 characters) |
| `Location source` | How the HPSA was located: `HRSA lat/long`, `ZIP centroid`, `county centroid (approx.)`, or `not located` |
| `Indeed search`, `Google jobs search` | Job-search links for the HPSA's city, using `--profession` |

HRSA occasionally renames or adds columns. Columns missing from a download are left out.

### `hpsa_ranked_clinic_sites.csv`

One row for each active service delivery site of a health center whose HPSA passed the filters.

| Column | Meaning |
|---|---|
| `Miles`, `Preferred` | As above, measured to the site itself |
| `HPSA Score`, `HPSA Name`, `HPSA ID`, `Designation Type` | The organization's HPSA |
| `Health Center Name` | The organization |
| `Site Name`, `Site Address`, `Site City`, `Site State Abbreviation`, `Site Postal Code` | The clinic |
| `Site Telephone Number`, `Site Web Address` | Contact details |
| `Health Center Service Delivery Site Location Setting Description` | Setting: Freestanding, Co-located with School, Hospital, and so on |
| `Health Center Location Type Description` | For example Permanent or Seasonal |
| `Operating Hours per Week` | Hours the site is open |
| `BHCMIS Organization Identification Number` | HRSA's organization id, used to join the two files |

### `hpsa_ranked.json`

```json
{
  "meta": { "origin": { "label": "Chicago, IL 60601", "lat": 41.8858, "lon": -87.6181 }, "discipline": "Primary Care", "min_score": 21, "...": "..." },
  "hpsas": [ { "Miles": 0.8, "HPSA Score": 21, "HPSA Name": "...", "...": "..." } ],
  "clinic_sites": [ { "Miles": 1.0, "Site Name": "...", "...": "..." } ]
}
```

### `hpsa_map.html`

A single HTML file with every located HPSA as a dot: green within the preferred radius, red beyond it. Click a dot for its name, score, and distance. A circle shows the preferred radius around the origin. The page loads Leaflet and OpenStreetMap tiles from the internet when opened.

### `summary.md`

Counts of HPSAs and clinic sites within the preferred radius, then tables of the nearest 30 clinic sites and nearest 30 HPSAs. In `--report-dir` mode it also lists HPSAs that are new or dropped since the previous month's folder.

## Input files for `report`

Both are optional, and working samples are in [`examples/`](../examples).

### `openings.csv`

One row per job opening you want ranked.

| Column | Required | Meaning |
|---|---|---|
| `title` | yes | Job title |
| `employer` | yes | Employer name. Matched against HRSA health center names and against keys in the profiles file |
| `city`, `state` | yes | Practice location, with a two-letter state |
| `credential_accepted` | no | Whether the posting accepts your credential. Start with `Yes` if it does, `No` if it rules it out, or `Not stated` |
| `posting_url` | no | Link to the posting |
| `miles` | no | Distance to use only when the city can't be located |

Extra columns are ignored.

### `employer_profiles.json`

Notes on employers, keyed by name. A key matches when it appears anywhere in the employer or health center name, ignoring case and punctuation, so `"Example Community Health"` matches `EXAMPLE COMMUNITY HEALTH & WELLNESS, INC`. Keys starting with `_` are ignored.

```json
{
  "Example Community Health": {
    "rating": 3.9,
    "rating_source": "Review site name, 120 reviews (2026-01)",
    "pros": ["Loan repayment eligible site type"],
    "cons": ["High patient volume reported in reviews"],
    "red_flags": ["Layoff notice filed in 2025"],
    "role_penalty": 0,
    "sources": ["https://www.example.org/about"]
  }
}
```

| Field | Meaning |
|---|---|
| `rating` | Employee rating from 1 to 5. Leave it out if unknown; the ranking then gives neutral credit |
| `rating_source` | Where the rating came from; shown in the PDF |
| `pros`, `cons` | Shown in the PDF. Leave out HPSA score, distance, and credential, which the report adds itself |
| `red_flags` | Each one subtracts points and is listed in red |
| `role_penalty` | Points to subtract when the role isn't a good fit, such as a non-clinical post |
| `sources` | Links shown under the location (first three) |

## Files written by `report`

### `hpsa_location_report.pdf`

1. **Summary** and the top three picks
2. **How locations are ranked**, with the weights used
3. **Ranking table** of the top 60 locations. Green marks a distance inside the preferred radius or a score of 21 or more
4. **Location details** for the top 30, plus every job opening further down: address, HPSA basis, pros, cons, red flags, point breakdown, and links
5. **Notes and sources**

### `location_ranking.csv`

Every ranked location, including those the PDF table cuts off.

| Column | Meaning |
|---|---|
| `name`, `employer`, `place` | The location |
| `kind` | `Opening`, `Clinic site`, or `Clinic sites` (a grouped set of school-based sites) |
| `miles` | Miles from the origin |
| `hpsa_score`, `hpsa_name`, `hpsa_basis` | HPSA evidence and whether it is the employer's own facility HPSA or an area HPSA |
| `opening`, `credential_status`, `url` | Opening details |
| `setting`, `address`, `phone` | Clinic details |
| `profile_key`, `rating`, `rating_source` | The matched employer profile |
| `total` | Total points |
| `pts ...` | Points for each factor |
| `pros`, `cons`, `red_flags` | Joined with ` | ` |
