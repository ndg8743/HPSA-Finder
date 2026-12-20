# Configuration

Settings come from three places. Later ones win:

1. Built-in defaults
2. A TOML config file
3. Command-line flags

## The config file

HPSA Finder looks for `hpsa-finder.toml`, then `.hpsa-finder.toml`, in the folder you run it from. Use `--config FILE` to point somewhere else.

Start from the example:

```bash
cp examples/hpsa-finder.toml hpsa-finder.toml
```

`hpsa-finder.toml` is listed in `.gitignore`, so your own location and preferences are never committed.

Every key is optional. An unknown key is an error, so a typo doesn't get silently ignored.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `origin` | string | none | Where to measure from: ZIP, `"lat,lon"`, or `"City, ST"` |
| `discipline` | string | `"primary-care"` | `"primary-care"`, `"dental"`, or `"mental-health"` |
| `min_score` | number | `21` | Minimum HPSA score |
| `preferred_miles` | number | `50` | Radius flagged as preferred |
| `max_miles` | number | none | Drop search results farther than this |
| `states` | list of strings | all | Limit to these states, such as `["NY", "CT"]` |
| `designation_types` | list of strings | all | Limit to designation types containing any of these |
| `rural_only` | boolean | `false` | Only Rural or Partially Rural HPSAs |
| `include_proposed_withdrawal` | boolean | `false` | Keep HPSAs proposed for withdrawal |
| `profession` | string | per discipline | Job title in the job-search links |
| `credential` | string | none | Credential the report rewards, such as `"DO"` |
| `report_max_miles` | number | `100` | Clinic sites farther than this stay out of the PDF |
| `cache_days` | number | `7` | Re-download HRSA files after this many days |

Hyphens and underscores are interchangeable in key names (`min-score` and `min_score` both work).

### Example

```toml
origin = "Asheville, NC"
discipline = "primary-care"
min_score = 19
preferred_miles = 60
states = ["NC", "TN", "SC", "VA"]
profession = "family nurse practitioner"
credential = "NP"
```

With that file in place, `hpsa-finder search` needs no arguments, and `hpsa-finder search 37201` overrides only the origin.

## Weights

The `[weights]` table controls the 100-point ranking in the PDF report. The defaults add up to 100 before penalties.

| Key | Default | Meaning |
|---|---|---|
| `hpsa` | `30` | Maximum points for HPSA score |
| `distance` | `25` | Maximum points for being close to the origin |
| `rating` | `15` | Maximum points for the employer's employee rating |
| `opening` | `25` | Maximum points for an open position |
| `setting` | `5` | Maximum points for clinic setting |
| `red_flag_penalty` | `3` | Points subtracted for each red flag |
| `red_flag_max` | `9` | Most that red flags can subtract |
| `distance_zero_at` | `100` | Distance in miles at which distance points reach zero |

```toml
[weights]
hpsa = 40          # care more about the shortage score
distance = 30      # and about staying close
rating = 10
opening = 15
setting = 5
distance_zero_at = 60
```

The weights don't have to total 100, but the report describes scores as "up to 100 points", so keeping that total makes it easier to read.

## Environment variables

| Variable | Meaning |
|---|---|
| `HPSA_FINDER_CACHE` | Folder for downloaded HRSA files. Default `~/.cache/hpsa-finder` |
