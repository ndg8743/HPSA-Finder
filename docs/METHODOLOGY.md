# Methodology

## 1. Source data

HRSA publishes one HPSA detail file per discipline:

| Discipline | File | Score range |
|---|---|---|
| Primary care | `BCD_HPSA_FCT_DET_PC.csv` | 0 to 25 |
| Dental health | `BCD_HPSA_FCT_DET_DH.csv` | 0 to 26 |
| Mental health | `BCD_HPSA_FCT_DET_MH.csv` | 0 to 25 |

Each file has one row per HPSA *component*: a county, census tract, or facility that is part of a designation. A single HPSA can span many rows.

HRSA renames columns from time to time, so the code looks up each field under a list of known names (`COLUMNS` in `src/hpsa_finder/hrsa.py`). A weekly CI job runs against the live files to catch changes.

## 2. Filters

Applied in this order:

1. **Discipline.** Rows whose `HPSA Discipline Class` matches the chosen discipline.
2. **Status.** `Designated` only. With `--include-proposed-withdrawal`, `Proposed For Withdrawal` is kept too. Withdrawn HPSAs are always dropped.
3. **Score.** `HPSA Score` at or above `--min-score`.
4. **State, designation type, rural.** If requested. Rural means HRSA's `Rural Status` is `Rural` or `Partially Rural`.
5. **One row per HPSA.** Rows are collapsed by HPSA ID. The component names are joined into the `Components` column so an area HPSA shows what it covers.

## 3. Locating the origin

| Input | How it is located |
|---|---|
| ZIP code | The ZIP's centroid from the `zipcodes` package |
| City, ST | The mean of the centroids of that city's ZIP codes |
| lat,lon | Used as given |

Everything is resolved offline. No address or location is sent to any service.

## 4. Locating each HPSA and measuring distance

Each HPSA gets the best coordinates available. The `Location source` column records which was used:

1. **HRSA lat/long**, when the file has coordinates. Facilities usually do.
2. **ZIP centroid**, from the HPSA's postal code.
3. **County centroid (approx.)**, the mean of the ZIP centroids in the HPSA's county. Area and population HPSAs often have no address, so this is the fallback. For a large county it can be off by tens of miles.
4. **Not located.** The HPSA stays in the output with a blank distance and sorts last.

Distance is the great-circle (haversine) distance in miles, using an Earth radius of 3,958.8 miles. It is a straight line, so driving distance is longer, sometimes much longer across water or mountains.

Results sort by distance, then by score, highest first. Nothing is removed for distance unless `--max-miles` is set. `--preferred-miles` only adds a flag.

## 5. Health center clinic sites

A health center (FQHC or look-alike) holds one facility HPSA that covers all of its clinics, but the HPSA file lists it once, at the organization's main address. A health center headquartered 80 miles away may run a clinic 10 miles away.

To fix that, each qualifying health center HPSA is joined to HRSA's **Health Center Service Delivery and Look-Alike Sites** file on `BHCMIS Organization Identification Number`. Only sites whose status is `Active` are kept. Distance is measured to each site's geocoded coordinates, or to the site's ZIP centroid if it has none.

The result is the clinic sites tab and `hpsa_ranked_clinic_sites.csv`. Rural health clinics, correctional facilities, and Indian Health Service facilities are not in the sites file, so they appear only in the HPSA list, at the address HRSA gives.

## 6. Location ranking

`hpsa-finder report` scores two kinds of location on the same scale:

- every job opening in `openings.csv`
- every clinic site from the search within `report_max_miles` (default 100), with school-based sites grouped into one entry per organization and city

### HPSA evidence for an opening

1. **Facility HPSA.** If the employer's name matches a health center with a site in the opening's city (at least 75% of the employer's significant words appear in the health center's name), the opening gets that organization's highest designated HPSA score.
2. **Area HPSA.** Otherwise it gets the highest-scoring geographic or population HPSA in the opening's county. This is weaker evidence. The job may sit outside the designated tracts, and it counts toward NHSC loan repayment only if the practice is an NHSC-approved site.
3. **None**, if neither is found.

Unlike the search, this lookup considers every designated HPSA regardless of `--min-score`, so an opening in a lower-scoring area is shown with its real score.

### Points

| Factor | Default max | Formula |
|---|---|---|
| HPSA score | 30 | `30 × score ÷ max score`. Area HPSAs earn half |
| Distance | 25 | `25 × (1 − miles ÷ 100)`, never below 0. Unknown distance earns 0 |
| Employee rating | 15 | `15 × (rating − 1) ÷ 4` for a 1-to-5 rating. No rating earns half |
| Job opening | 25 | 12.5 for an opening. Then 12.5 more if `credential_accepted` starts with "Yes", 5 if it is blank or "Not stated", and 0 if it says no |
| Setting | 5 | 5 for freestanding or office, 2 for school-based, 3 for anything else |
| Role fit | 0 | Minus the profile's `role_penalty`, if any |
| Red flags | 0 | Minus 3 for each, to a maximum of 9 |

A clinic site with no listed opening can score at most 75. The weights are set in the [`[weights]` table](CONFIGURATION.md#weights).

Ties sort by distance.

## 7. Known limits

- **Straight-line distance.** Not drive time.
- **Approximate area locations.** County-centroid placements are rough.
- **Area HPSAs and eligibility.** A high-scoring area HPSA does not make every practice in it eligible for loan repayment. Confirm a site's status in the NHSC Health Workforce Connector or with the employer.
- **Score thresholds change.** NHSC sets funding tiers each application cycle. The default cutoff of 21 is a starting point, not a guarantee.
- **Scores change.** HRSA updates designations continuously. Rerun regularly; `--report-dir` shows what changed.
- **Openings are yours.** The tool does not scrape job boards. The ranking is only as current as the `openings.csv` you give it.
- **Employer name matching is fuzzy.** A similarly named but unrelated organization in the same city could be matched. `hpsa_basis` in `location_ranking.csv` shows what was matched.
- **U.S. ZIP data.** ZIP centroids cover the 50 states, D.C., and territories with ZIP codes. Very new ZIP codes may be missing; use coordinates instead.
