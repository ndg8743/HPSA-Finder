"""Settings: built-in defaults, overridden by a TOML config file, overridden by command-line flags."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field, fields
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

DEFAULT_CONFIG_NAMES = ("hpsa-finder.toml", ".hpsa-finder.toml")


@dataclass
class Weights:
    """Points out of 100 for each ranking factor in the PDF report."""

    hpsa: float = 30
    distance: float = 25
    rating: float = 15
    opening: float = 25
    setting: float = 5
    red_flag_penalty: float = 3
    red_flag_max: float = 9
    distance_zero_at: float = 100  # miles at which distance points reach 0


@dataclass
class Settings:
    origin: str | None = None  # ZIP, "lat,lon" or "City, ST"
    discipline: str = "primary-care"
    min_score: float = 21
    preferred_miles: float = 50
    max_miles: float | None = None
    states: list[str] = field(default_factory=list)
    designation_types: list[str] = field(default_factory=list)
    rural_only: bool = False
    include_proposed_withdrawal: bool = False
    profession: str | None = None  # used in job-search links; defaults per discipline
    credential: str | None = None  # e.g. "DO": the report rewards openings that say it is accepted
    report_max_miles: float = 100
    cache_days: float = 7
    weights: Weights = field(default_factory=Weights)


def find_config(explicit: str | None = None, cwd: Path | None = None) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.exists():
            raise FileNotFoundError(f"Config file not found: {explicit}")
        return p
    for name in DEFAULT_CONFIG_NAMES:
        p = (cwd or Path.cwd()) / name
        if p.exists():
            return p
    return None


def load_settings(path: Path | None) -> Settings:
    s = Settings()
    if path is None:
        return s
    with open(path, "rb") as fh:
        data = tomllib.load(fh)
    known = {f.name for f in fields(Settings)} - {"weights"}
    for key, value in data.items():
        key = key.replace("-", "_")
        if key == "weights":
            wk = {f.name for f in fields(Weights)}
            for k, v in value.items():
                k = k.replace("-", "_")
                if k not in wk:
                    raise ValueError(f"Unknown [weights] key '{k}' in {path}")
                setattr(s.weights, k, float(v))
        elif key in known:
            if key in ("origin",) and value is not None:
                value = str(value)
            setattr(s, key, value)
        else:
            raise ValueError(f"Unknown config key '{key}' in {path}")
    return s
