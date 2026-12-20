import json
import shutil

import openpyxl
import pandas as pd
import pytest

from hpsa_finder.cli import main


@pytest.fixture
def base(hpsa_csv, sites_csv):
    return ["--hpsa-csv", str(hpsa_csv), "--sites-csv", str(sites_csv), "-q"]


def test_search_writes_every_format(tmp_path, base):
    out = tmp_path / "out"
    assert main(["search", "60601", "-o", str(out), "--format", "all", *base]) == 0
    names = {p.name for p in out.iterdir()}
    assert names == {
        "hpsa_ranked.xlsx",
        "hpsa_ranked.csv",
        "hpsa_ranked_clinic_sites.csv",
        "hpsa_ranked.json",
        "hpsa_ranked.geojson",
        "hpsa_map.html",
        "summary.md",
        "run.json",
    }
    assert len(pd.read_csv(out / "hpsa_ranked.csv")) == 3
    wb = openpyxl.load_workbook(out / "hpsa_ranked.xlsx")
    assert wb.sheetnames == ["Clinic sites Primary Care 21+", "HPSAs Primary Care 21+"]
    doc = json.loads((out / "hpsa_ranked.json").read_text())
    assert doc["meta"]["origin"]["label"] == "Chicago, IL 60601" and len(doc["clinic_sites"]) == 3
    geo = json.loads((out / "hpsa_ranked.geojson").read_text())
    assert len(geo["features"]) == 3 and geo["features"][0]["geometry"]["type"] == "Point"
    assert "leaflet" in (out / "hpsa_map.html").read_text()
    assert "sorted by miles from Chicago, IL 60601" in (out / "summary.md").read_text()


def test_search_prints_table(tmp_path, base, capsys):
    main(["search", "53202", "-o", str(tmp_path / "o"), *base[:-1]])
    text = capsys.readouterr().out
    assert "measured from Milwaukee, WI 53202" in text and "ZIP Only Clinic" in text


def test_origin_is_required_and_validated(tmp_path, base, capsys):
    assert main(["search", "-o", str(tmp_path / "o"), *base]) == 2
    assert "No origin given" in capsys.readouterr().err
    assert main(["search", "00000", "-o", str(tmp_path / "o"), *base]) == 2
    assert "Could not locate" in capsys.readouterr().err
    assert main(["search", "60601", "--format", "pdf", "-o", str(tmp_path / "o"), *base]) == 2


def test_config_file_supplies_origin_and_flags_override(tmp_path, base):
    (tmp_path / "hpsa-finder.toml").write_text('origin = "53202"\nstates = ["WI"]\n')
    assert main(["search", "-o", "o1", *base]) == 0  # cwd is tmp_path (see conftest)
    assert json.loads((tmp_path / "o1" / "run.json").read_text())["origin"]["label"] == "Milwaukee, WI 53202"
    assert len(pd.read_csv(tmp_path / "o1" / "hpsa_ranked.csv")) == 1
    assert main(["search", "60601", "--state", "IL,WI", "-o", "o2", *base]) == 0
    assert len(pd.read_csv(tmp_path / "o2" / "hpsa_ranked.csv")) == 3


def test_report_dir_diffs_against_previous_run(tmp_path, base, hpsa_csv):
    reports = tmp_path / "reports"
    prev = reports / "2000-01"
    prev.mkdir(parents=True)
    pd.DataFrame({"HPSA ID": ["1000000001", "999"], "HPSA Name": ["A", "Gone Clinic"]}).to_csv(
        prev / "hpsa_ranked.csv", index=False
    )
    assert main(["search", "60601", "--report-dir", str(reports), *base]) == 0
    month = next(d for d in reports.iterdir() if d.name != "2000-01")
    text = (month / "summary.md").read_text()
    assert "## Changes since 2000-01" in text and "- New: 2" in text and "- Dropped: 1" in text
    assert "DROPPED Gone Clinic" in text


def test_report_builds_pdf(tmp_path, base, examples):
    out = tmp_path / "out"
    main(["search", "60601", "-o", str(out), *base])
    shutil.copy(examples / "openings.csv", out / "openings.csv")
    shutil.copy(examples / "employer_profiles.json", out / "employer_profiles.json")
    assert main(["report", str(out), "--credential", "DO", *base]) == 0
    pdf = out / "hpsa_location_report.pdf"
    assert pdf.read_bytes().startswith(b"%PDF") and pdf.stat().st_size > 3000
    ranking = pd.read_csv(out / "location_ranking.csv")
    assert len(ranking) == 6 and ranking["total"].is_monotonic_decreasing


def test_report_without_openings_and_errors(tmp_path, base, capsys):
    out = tmp_path / "out"
    main(["search", "60601", "-o", str(out), *base])
    assert main(["report", str(out), *base]) == 0  # clinic sites only
    assert main(["report", str(tmp_path / "nope"), *base]) == 2
    assert "Run 'hpsa-finder search' first" in capsys.readouterr().err


def test_cache_commands(tmp_path, capsys):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.csv").write_text("x")
    assert main(["cache", "info", "--cache-dir", str(cache)]) == 0
    assert "a.csv" in capsys.readouterr().out
    assert main(["cache", "clear", "--cache-dir", str(cache)]) == 0
    assert not cache.exists()


@pytest.mark.network
def test_live_hrsa_download(tmp_path):
    assert (
        main(["search", "60601", "-o", str(tmp_path / "o"), "--cache-dir", str(tmp_path / "c"), "-q", "--no-sites"])
        == 0
    )
    assert len(pd.read_csv(tmp_path / "o" / "hpsa_ranked.csv")) > 50
