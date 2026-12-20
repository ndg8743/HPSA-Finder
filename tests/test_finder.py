import pytest

from hpsa_finder import hrsa
from hpsa_finder.constants import DISCIPLINES
from hpsa_finder.finder import MILES, PREFERRED, SearchOptions, expand_sites, job_links, rank_hpsas
from hpsa_finder.geo import resolve_origin

PC = DISCIPLINES["primary-care"]


def run(hpsa_csv, origin="60601", **kw):
    opt_keys = {"preferred_miles", "max_miles", "profession"}
    opts = SearchOptions(resolve_origin(origin), **{k: kw.pop(k) for k in list(kw) if k in opt_keys})
    raw = hrsa.read_csv(hpsa_csv)
    filtered, c = hrsa.filter_hpsas(raw, PC, **{"min_score": 21, **kw})
    return raw, filtered, c, opts, rank_hpsas(filtered, c, opts)


def test_filters_score_status_discipline_and_dedupes(hpsa_csv):
    *_, c, _, out = run(hpsa_csv)
    assert sorted(out[c["id"]]) == ["1000000001", "1000000002", "1000000006"]
    row = out[out[c["id"]] == "1000000002"].iloc[0]
    assert row["Components"] == "Tract 1; Tract 2"
    assert out[out[c["id"]] == "1000000001"].iloc[0][c["name"]] == "EXAMPLE COMMUNITY HEALTH & WELLNESS"


def test_sorted_nearest_first_with_location_fallbacks(hpsa_csv):
    *_, c, _, out = run(hpsa_csv)
    assert list(out[c["id"]]) == ["1000000001", "1000000006", "1000000002"]
    assert list(out["Location source"]) == ["HRSA lat/long", "ZIP centroid", "county centroid (approx.)"]
    assert out[MILES].iloc[0] < 5
    assert out[MILES].iloc[1] == pytest.approx(81, abs=6)  # Chicago to Milwaukee
    assert list(out[PREFERRED]) == ["YES", "", ""]


def test_origin_changes_ranking(hpsa_csv):
    *_, c, _, out = run(hpsa_csv, origin="Milwaukee, WI")
    assert out[c["id"]].iloc[0] == "1000000006"
    *_, out2 = run(hpsa_csv, origin="39.80,-89.65")
    assert out2[c["id"]].iloc[0] == "1000000002"


def test_options(hpsa_csv):
    *_, c, _, out = run(hpsa_csv, include_proposed_withdrawal=True)
    assert "1000000005" in set(out[c["id"]])
    *_, out = run(hpsa_csv, states=["wi"])
    assert list(out[c["id"]]) == ["1000000006"]
    *_, out = run(hpsa_csv, max_miles=10)
    assert list(out[c["id"]]) == ["1000000001"]
    *_, out = run(hpsa_csv, rural_only=True)
    assert list(out[c["id"]]) == ["1000000002"]
    *_, out = run(hpsa_csv, designation_types=["rural health"])
    assert list(out[c["id"]]) == ["1000000006"]
    *_, out = run(hpsa_csv, min_score=0)
    assert "1000000003" in set(out[c["id"]])
    *_, out = run(hpsa_csv, min_score=26)
    assert out.empty and MILES in out.columns


def test_other_discipline(hpsa_csv):
    raw = hrsa.read_csv(hpsa_csv)
    filtered, c = hrsa.filter_hpsas(raw, DISCIPLINES["dental"], min_score=21)
    assert list(filtered[c["id"]]) == ["2000000001"]


def test_missing_columns_raise(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="missing required columns"):
        hrsa.filter_hpsas(hrsa.read_csv(bad), PC)


def test_expand_sites(hpsa_csv, sites_csv):
    raw, filtered, c, opts, _ = run(hpsa_csv)
    sites = expand_sites(filtered, raw, c, hrsa.active_sites(sites_csv), opts)
    assert list(sites["Site Name"]) == ["Example Main Clinic", "Example Evanston Clinic", "Example High School SBHC"]
    assert sites[MILES].iloc[0] < 1
    assert sites[MILES].iloc[2] == pytest.approx(12, abs=4)  # no coordinates: falls back to the site ZIP
    assert set(sites[c["score"]]) == {22}


def test_job_links_use_profession():
    links = job_links("Chicago", "IL", "dentist")
    assert "q=dentist" in links["Indeed search"] and "Chicago%2C+IL" in links["Indeed search"]
