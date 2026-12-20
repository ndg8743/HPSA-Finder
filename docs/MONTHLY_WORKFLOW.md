# Monthly workflow

HPSA scores, clinic sites, and job postings all change. This routine takes about half an hour a month and keeps a dated record of what changed.

It assumes a `hpsa-finder.toml` in the folder you work from, holding your origin and preferences (see [Configuration](CONFIGURATION.md)).

## 1. Run the search

```bash
hpsa-finder search --report-dir reports --refresh
```

This writes `reports/YYYY-MM/`. Open `summary.md` first: the "Changes since" section lists HPSAs that crossed your score cutoff or dropped out since last month.

## 2. Update your openings

Copy last month's list forward, then edit it:

```bash
cp reports/2026-01/openings.csv reports/2026-02/openings.csv
```

- Open each `posting_url`. Delete rows whose posting has closed.
- Search for new postings near the closest sites in `summary.md`. The `Indeed search` and `Google jobs search` columns in `hpsa_ranked.xlsx` are ready-made links for each area. Health centers often post only on their own careers page, which is in the `Site Web Address` column. The NHSC [Health Workforce Connector](https://connector.hrsa.gov/) lists openings at NHSC-approved sites.
- Set `credential_accepted` from the posting's wording. Use `Yes` only when the posting says so.

## 3. Update employer notes

For each employer in `openings.csv` and each nearby health center, add or refresh an entry in `employer_profiles.json`: an employee rating with its source, a few pros and cons, and any red flags, such as layoff notices, labor board cases, or a pending sale or closure. Record where each came from in `sources`.

Keep one `employer_profiles.json` in your working folder so it carries over month to month. The report finds it there automatically.

## 4. Build the report

```bash
hpsa-finder report reports/2026-02
```

Read `hpsa_location_report.pdf`. `location_ranking.csv` has the full list if you want to re-sort it yourself.

## 5. Compare with last month

Open this month's and last month's `location_ranking.csv` side by side and compare the `total` column to see which locations moved up or down, and why (the `pts` columns show each factor).

## Automating step 1

Step 1 is the only part that needs no judgment, so it is easy to schedule. With cron, at 8 AM on the 1st of each month:

```cron
0 8 1 * * cd /path/to/your/folder && /path/to/.venv/bin/hpsa-finder search --report-dir reports --refresh -q
```

## Keeping your data private

`reports/`, `hpsa-output/`, `hpsa-finder.toml`, `openings.csv`, and `employer_profiles.json` are all in this repository's `.gitignore`. If you work inside a clone, your location and job search stay out of version control.
