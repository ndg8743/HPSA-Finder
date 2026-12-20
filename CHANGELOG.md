# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-20

### Added

- `hpsa-finder search`: filter HPSAs by discipline, score, state, designation type and rural status, and rank them by distance from any ZIP code, city, or coordinate.
- Primary care, dental health and mental health disciplines.
- Expansion of health center HPSAs to every active clinic site.
- Excel, CSV, JSON, GeoJSON, HTML map and Markdown summary outputs.
- Dated run folders with a list of HPSAs added and dropped since the previous run.
- `hpsa-finder report`: a ranked PDF of clinic sites and user-supplied job openings, with configurable weights.
- `hpsa-finder cache`: inspect and clear downloaded HRSA files.
- TOML config file support.
- Test suite, CI on Linux, macOS and Windows, a weekly live-data check, and a release workflow that publishes the built packages.
