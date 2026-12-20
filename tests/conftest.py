from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"
EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture
def hpsa_csv():
    return DATA / "hpsa_sample.csv"


@pytest.fixture
def sites_csv():
    return DATA / "sites_sample.csv"


@pytest.fixture
def examples():
    return EXAMPLES


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path, monkeypatch):
    """Run every test in an empty folder so a developer's own hpsa-finder.toml is never picked up."""
    monkeypatch.chdir(tmp_path)
