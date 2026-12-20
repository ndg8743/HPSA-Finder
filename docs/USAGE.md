# Usage

HPSA Finder has three commands:

| Command | Purpose |
|---|---|
| [`hpsa-finder search`](#search) | Filter HPSAs and rank them by distance from a starting point |
| [`hpsa-finder report`](#report) | Turn a search plus your job openings into a ranked PDF |
| [`hpsa-finder cache`](#cache) | Show or clear the downloaded HRSA files |

Run any command with `--help` for a short reference. `hpsa-finder --version` prints the version.

## search

```
hpsa-finder search [ORIGIN] [options]
```

### The origin

`ORIGIN` is where distances are measured from. It can be:

| Form | Example | Located by |
|---|---|---|
| 5-digit ZIP code | `60601` | ZIP centroid |
| City and state | `"Denver, CO"` | Mean of the city's ZIP centroids |
| Latitude, longitude | `"33.75,-84.39"` | Exactly as given |

Quote anything containing a space or comma. If you leave the origin out, it is read from `origin` in your [config file](CONFIGURATION.md). There is no built-in default; with no origin anywhere, the command stops with an error.

### Filter options

| Option | Default | Meaning |
|---|---|---|
| `-d`, `--discipline` | `primary-care` | `primary-care`, `dental`, or `mental-health` |
| `--min-score N` | `21` | Keep HPSAs scoring N or higher. Use `0` for all |
| `--state ST` | all | Only these states. Repeat it or use commas: `--state NY,CT` |
| `--designation-type TEXT` | all | Only designation types containing TEXT (case-insensitive, repeatable). Examples: `"Health Center"`, `"Rural Health Clinic"`, `Geographic`, `Population`, `Correctional`, `Indian` |
| `--rural-only` | off | Only HPSAs HRSA marks Rural or Partially Rural |
| `--include-proposed-withdrawal` | off | Also keep HPSAs with status "Proposed For Withdrawal". They are still designated until HRSA withdraws them |

### Distance options

| Option | Default | Meaning |
|---|---|---|
| `--preferred-miles M` | `50` | Results within M miles get `YES` in the `Preferred` column |
| `--max-miles M` | none | Drop results farther than M miles. By default nothing is dropped |

### Output options

| Option | Default | Meaning |
|---|---|---|
| `-o`, `--out-dir DIR` | `hpsa-output` | Folder to write to |
| `--report-dir DIR` | off | Dated mode: write to `DIR/YYYY-MM/` and add a "Changes since" section to the summary, comparing against the most recent earlier month in `DIR` |
| `--format LIST` | `xlsx,csv,summary` | Comma-separated: `xlsx`, `csv`, `json`, `geojson`, `map`, `summary`, or `all` |
| `--top N` | `15` | Rows to print to the terminal. `0` prints none |
| `--no-sites` | off | Skip expanding health center HPSAs to their clinic sites (faster, and skips the second download) |
| `--profession TEXT` | per discipline | Job title used in the generated job-search links, such as `"family medicine physician"` or `"nurse practitioner"` |
| `-q`, `--quiet` | off | Print nothing but errors |

See [Outputs](OUTPUTS.md) for what each file contains.

### Data options

These are shared by `search` and `report`.

| Option | Default | Meaning |
|---|---|---|
| `--config FILE` | `./hpsa-finder.toml` if present | Config file to read |
| `--cache-dir DIR` | `~/.cache/hpsa-finder` | Where HRSA downloads are kept. The `HPSA_FINDER_CACHE` environment variable sets it too |
| `--refresh` | off | Download fresh HRSA files even if the cache is recent |
| `--hpsa-csv FILE` | download | Use a HPSA detail CSV you already have |
| `--sites-csv FILE` | download | Use a health center sites CSV you already have |

HRSA files are cached for 7 days (`cache_days` in the config file).

### Examples

```bash
# Everything scoring 21+ nationwide, nearest first
hpsa-finder search 90210

# Only health centers and rural health clinics within 150 miles
hpsa-finder search 73301 --designation-type "Health Center" --designation-type "Rural Health Clinic" --max-miles 150

# Rural mental health HPSAs in three states, scoring 19+
hpsa-finder search "Billings, MT" -d mental-health --rural-only --state MT,WY,ND --min-score 19

# Machine-readable output only, nothing printed
hpsa-finder search 30303 --format json,geojson -q

# An interactive map (open hpsa-output/hpsa_map.html in a browser)
hpsa-finder search 02139 --max-miles 300 --format map

# Work offline from files you downloaded yourself
hpsa-finder search 60601 --hpsa-csv BCD_HPSA_FCT_DET_PC.csv --sites-csv Health_Center_Service_Delivery_and_LookAlike_Sites.csv
```

## report

```
hpsa-finder report RUN_DIR [options]
```

Builds `hpsa_location_report.pdf` and `location_ranking.csv` in `RUN_DIR`, a folder written by `hpsa-finder search`. The origin, discipline, and score cutoff are read from that run, so you don't repeat them.

The report ranks two kinds of location together:

- **Clinic sites** from the search that are within `--max-miles`. School-based sites are grouped into one entry per organization and city.
- **Job openings** you list in `openings.csv`. This file is optional; without it the report ranks clinic sites only.

Each location gets up to 100 points. [Methodology](METHODOLOGY.md#6-location-ranking) explains the formula, and [Configuration](CONFIGURATION.md#weights) shows how to change the weights.

| Option | Default | Meaning |
|---|---|---|
| `--openings FILE` | `RUN_DIR/openings.csv` | Your list of job openings. Format in [Outputs](OUTPUTS.md#openingscsv) |
| `--profiles FILE` | `RUN_DIR/employer_profiles.json`, then `./employer_profiles.json` | Ratings, pros, cons, and red flags per employer. Format in [Outputs](OUTPUTS.md#employer_profilesjson) |
| `--credential TEXT` | none | What the `credential_accepted` column in `openings.csv` refers to, such as `DO`, `NP`, or `PA`. Openings that say it is accepted score higher |
| `--max-miles M` | `100` | Clinic sites farther than this are left out of the PDF. Openings are always included |
| `--out FILE` | `RUN_DIR/hpsa_location_report.pdf` | Where to write the PDF |

`report` also accepts the [data options](#data-options) above. It needs the HRSA files only when there are openings to score.

### Example

```bash
hpsa-finder search 60601 -o june
cp examples/openings.csv examples/employer_profiles.json june/   # then edit them
hpsa-finder report june --credential DO
```

## cache

```bash
hpsa-finder cache info    # list downloaded files, sizes and dates
hpsa-finder cache clear   # delete them
```

Both accept `--cache-dir DIR`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | A file or network error, such as HRSA being unreachable |
| 2 | A usage problem: no origin, an unknown ZIP, a bad option, or a bad config file |
