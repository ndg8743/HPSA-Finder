# HPSA Finder

[![CI](https://github.com/ndg8743/hpsa-finder/actions/workflows/ci.yml/badge.svg)](https://github.com/ndg8743/hpsa-finder/actions/workflows/ci.yml)

Find **Health Professional Shortage Areas (HPSAs)** by shortage score and rank them by distance from **any U.S. ZIP code, city, or coordinate**.

HRSA publishes every HPSA in the country, but its tools don't answer the question a clinician looking for a loan-repayment job usually has: *which high-scoring sites are closest to where I want to live?* HPSA Finder downloads HRSA's public data, filters it, measures the distance to every site, and writes a sorted spreadsheet, a map, and an optional ranked PDF report.

```console
$ hpsa-finder search 60601 --min-score 21
574 Primary Care HPSAs with score >= 21, measured from Chicago, IL 60601
5,034 health center clinic sites in those HPSAs
 Miles  HPSA Score                                 HPSA Name HPSA City Common State Abbreviation
   0.8          21  COMMUNITY HEALTH PARTNERSHIP OF ILLINOIS   Chicago                        IL
   1.3          21           ACCESS COMMUNITY HEALTH NETWORK   Chicago                        IL
   1.8          21 THE NEAR NORTH HEALTH SERVICE CORPORATION   Chicago                        IL
   ...
Wrote hpsa_ranked.xlsx, hpsa_ranked.csv, hpsa_ranked_clinic_sites.csv, summary.md to hpsa-output/
```

## Features

- **Any starting point.** A 5-digit ZIP (`60601`), a city (`"Denver, CO"`), or coordinates (`"33.75,-84.39"`). Nothing is hard-coded.
- **Three disciplines.** Primary care, dental health, and mental health HPSAs.
- **Filters.** Minimum score, states, designation type, rural only, maximum distance, and whether to include HPSAs proposed for withdrawal.
- **Clinic-level distances.** HRSA lists a health center HPSA at the organization's headquarters. HPSA Finder expands each one to all of its active clinic sites, so the distance is to the building you would work in.
- **Six output formats.** Excel, CSV, JSON, GeoJSON, an interactive HTML map, and a Markdown summary.
- **Month-over-month tracking.** Dated run folders with a list of HPSAs added and dropped since the previous run.
- **Ranked PDF report.** Combine the clinic sites with job openings and employer notes you supply into one 100-point ranking with pros, cons, and red flags. The weights are configurable.
- **Config file.** Keep your origin and preferences in `hpsa-finder.toml` instead of retyping flags.
- **Download cache.** HRSA files are fetched once and reused for a week.

## Install

Requires Python 3.10 or newer.

```bash
git clone https://github.com/ndg8743/hpsa-finder.git
cd hpsa-finder
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install .
```

This installs the `hpsa-finder` command. `python -m hpsa_finder` works too.

## Quick start

```bash
# Primary care HPSAs scoring 21+, nearest to a ZIP code
hpsa-finder search 60601

# Mental health HPSAs scoring 18+ within 200 miles of a city, with a map
hpsa-finder search "Denver, CO" -d mental-health --min-score 18 --max-miles 200 --format xlsx,map

# Dental HPSAs in two states, measured from coordinates, every output format
hpsa-finder search "33.75,-84.39" -d dental --state GA,AL --format all -o atlanta-dental

# Track changes month to month
hpsa-finder search 60601 --report-dir reports

# Rank clinic sites and your own list of job openings into a PDF
cp examples/openings.csv examples/employer_profiles.json hpsa-output/
hpsa-finder report hpsa-output --credential DO
```

The first run downloads about 60 MB from `data.hrsa.gov`. Later runs reuse the cached copy.

## Documentation

| Guide | What it covers |
|---|---|
| [Usage](docs/USAGE.md) | Every command and option, with examples |
| [Configuration](docs/CONFIGURATION.md) | The `hpsa-finder.toml` file and ranking weights |
| [Outputs](docs/OUTPUTS.md) | Every file and column the tool writes, and the input files for the report |
| [Methodology](docs/METHODOLOGY.md) | Data sources, filters, how distance is measured, the ranking formula, and known limits |
| [Monthly workflow](docs/MONTHLY_WORKFLOW.md) | A repeatable monthly job-search routine built on the tool |
| [Development](docs/DEVELOPMENT.md) | Project layout, tests, CI/CD, and how to cut a release |

## What is an HPSA score?

HRSA scores each shortage area: 0 to 25 for primary care and mental health, 0 to 26 for dental health. A higher score means a more severe shortage. The National Health Service Corps (NHSC) uses the score to prioritize loan repayment awards, and a primary care score of 21 or higher has typically been in the top funding tier. Check the current NHSC application guidance for the cutoffs that apply in a given year.

## Data sources

All data comes from HRSA's public downloads at <https://data.hrsa.gov/data/download>:

- HPSA detail files for primary care, dental health, and mental health (`BCD_HPSA_FCT_DET_PC.csv`, `_DH.csv`, `_MH.csv`)
- Health Center Service Delivery and Look-Alike Sites (`Health_Center_Service_Delivery_and_LookAlike_Sites.csv`)

ZIP code centroids come from the offline [`zipcodes`](https://pypi.org/project/zipcodes/) package, so no geocoding service or API key is needed.

HRSA data lists shortage areas and facilities, not job openings. The tool adds job-search links for each area, and the PDF report ranks openings that you collect yourself.

## Limits

Distances are straight-line miles, not driving distance. An area HPSA does not make every practice inside it eligible for loan repayment; the practice must be an NHSC-approved site. This tool is not affiliated with HRSA or NHSC, and nothing here is financial or career advice. See [Methodology](docs/METHODOLOGY.md) for details.

## License

[MIT](LICENSE)
