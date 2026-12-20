# Development

## Setup

```bash
git clone https://github.com/ndg8743/HPSA-Finder.git
cd HPSA-Finder
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Project layout

```
src/hpsa_finder/
  cli.py         Argument parsing and the search, report and cache commands
  config.py      Settings and weights; loads hpsa-finder.toml
  constants.py   HRSA URLs and per-discipline facts
  geo.py         Origin parsing, ZIP/city/county centroids, haversine distance
  hrsa.py        Download, cache, load and filter the HRSA files
  finder.py      Distance ranking and clinic-site expansion
  output.py      Excel, JSON, GeoJSON, HTML map and Markdown summary writers
  ranking.py     Scoring of openings and clinic sites for the report
  report.py      PDF rendering
tests/
  data/          Small fictional HRSA-format files used by the tests
examples/        Sample config, openings and employer profiles (fictional)
docs/            User and developer guides
.github/         CI, release and scheduled workflows
```

The modules depend on each other in one direction: `cli` calls `hrsa`, `finder`, `output`, `ranking`, and `report`; those call `geo`, `config`, and `constants`.

## Tests

```bash
pytest                         # unit and CLI tests, offline, about a second
pytest --cov=hpsa_finder       # with coverage
pytest -m network              # live download from data.hrsa.gov
```

The default run is fully offline. It uses the fictional files in `tests/data/`, and every test runs in an empty temporary folder so your own `hpsa-finder.toml` can't affect it. Tests marked `network` are skipped unless you ask for them.

When HRSA changes a column name, add the new name to `COLUMNS` in `hrsa.py` and to the sample files if a test should cover it.

## Lint and format

```bash
ruff check .
ruff format .
```

The line length is 120. CI fails on lint errors or unformatted files.

## Continuous integration

Workflows live in `.github/workflows/`.

| Workflow | Runs on | What it does |
|---|---|---|
| `ci.yml` | Every push to `main` and every pull request | Lints with ruff. Runs the tests on Python 3.10 to 3.13 on Linux, and 3.12 on Windows and macOS, failing under 85% coverage. Builds the wheel and sdist, installs the wheel, and runs the CLI end to end. Uploads the built packages and the coverage report as artifacts |
| `hrsa-check.yml` | Mondays at 09:17 UTC, or on demand | Runs the `network` tests and a search for each discipline against the live HRSA files, so a renamed column or moved file shows up as a failed run |
| `release.yml` | **Run workflow** on `main`, or a pushed tag starting with `v` | Checks the version, that it hasn't been released already, and that `CHANGELOG.md` has a section for it. Then it lints, tests, builds, and publishes a GitHub Release with the wheel and sdist attached. The changelog section becomes the release notes |

Dependabot (`.github/dependabot.yml`) opens monthly pull requests for GitHub Actions and Python dependency updates.

## Releasing

1. Update `__version__` in `src/hpsa_finder/__init__.py`.
2. Add a section to `CHANGELOG.md` headed `## [1.1.0] - YYYY-MM-DD`. It becomes the release notes.
3. Commit and push to `main`.
4. Start the release in either of two ways:

   - On GitHub, open **Actions**, choose **Release**, and click **Run workflow** on `main`. The workflow creates the tag `v1.1.0` for you.
   - Or push the tag yourself:

     ```bash
     git tag v1.1.0
     git push origin v1.1.0
     ```

The release workflow does the rest. It stops before publishing if a pushed tag and `__version__` disagree, if the changelog has no section for the version, or if that version has already been released.

To install a released version elsewhere, download the wheel from the release page and `pip install` it, or install straight from the tag:

```bash
pip install "git+https://github.com/ndg8743/HPSA-Finder.git@v1.1.0"
```

## Contributing

1. Create a branch.
2. Add or update tests with your change.
3. Run `ruff check . && ruff format . && pytest`.
4. Open a pull request. CI must pass.

Never commit real personal data: no home ZIP codes in defaults, tests, or docs, and no real job-search files. Tests and examples use fictional organizations and public example locations.
