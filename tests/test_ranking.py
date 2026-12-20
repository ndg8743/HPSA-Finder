import pytest

from hpsa_finder import hrsa, ranking
from hpsa_finder.config import Weights
from hpsa_finder.constants import DISCIPLINES
from hpsa_finder.geo import resolve_origin

W = Weights()


def loc(**kw):
    base = {
        "hpsa_score": 25,
        "hpsa_basis": "facility HPSA",
        "miles": 0,
        "opening": True,
        "credential_status": "Yes (MD or DO)",
        "setting": "Office",
    }
    return {**base, **kw}


def test_perfect_location_scores_100():
    total, pts = ranking.score_location(loc(), {"rating": 5}, W)
    assert total == 100
    assert pts == {
        "HPSA score": 30,
        "Distance": 25,
        "Employee rating": 15,
        "Job opening": 25,
        "Setting": 5,
        "Red flags": 0,
    }


def test_score_factors():
    s = lambda x, p=None: ranking.score_location(x, p or {}, W)[1]  # noqa: E731
    assert s(loc(hpsa_basis="area HPSA in X"))["HPSA score"] == 15
    assert s(loc(hpsa_score=None))["HPSA score"] == 0
    assert s(loc(miles=50))["Distance"] == 12.5
    assert s(loc(miles=400))["Distance"] == 0
    assert s(loc(miles=None))["Distance"] == 0
    assert s(loc())["Employee rating"] == 7.5
    assert s(loc(credential_status="Not stated"))["Job opening"] == 17.5
    assert s(loc(credential_status="No (MD only)"))["Job opening"] == 12.5
    assert s(loc(opening=False))["Job opening"] == 0
    assert s(loc(setting="Co-located with School"))["Setting"] == 2
    assert s(loc(), {"red_flags": ["a", "b"]})["Red flags"] == -6
    assert s(loc(), {"red_flags": list("abcde")})["Red flags"] == -9
    assert s(loc(), {"role_penalty": 4})["Role fit"] == -4


def test_custom_weights():
    w = Weights(hpsa=50, distance=50, rating=0, opening=0, setting=0)
    assert ranking.score_location(loc(), {}, w)[0] == 100


def test_profile_matching():
    profiles = {"_about": "x", "Example Community Health": {"rating": 4}}
    assert ranking.profile_for("EXAMPLE COMMUNITY HEALTH & WELLNESS, INC", profiles)[0] == "Example Community Health"
    assert ranking.profile_for("Someone Else", profiles) == (None, {})


def test_read_openings_aliases(tmp_path, examples):
    rows = ranking.read_openings(examples / "openings.csv")
    assert len(rows) == 3 and rows[0]["credential"].startswith("Yes") and rows[0]["url"].startswith("https://")
    legacy = tmp_path / "o.csv"
    legacy.write_text(
        "title,employer,city,state,miles_from_12345,do_accepted,posting_url\nDoc,Org,Chicago,IL,3,Yes,u\n,,,,,,\n"
    )
    rows = ranking.read_openings(legacy)
    assert rows == [
        {
            "title": "Doc",
            "employer": "Org",
            "city": "Chicago",
            "state": "IL",
            "credential": "Yes",
            "url": "u",
            "miles": "3",
        }
    ]


@pytest.fixture
def built(hpsa_csv, sites_csv, examples):
    import json

    from hpsa_finder.finder import SearchOptions, expand_sites, rank_hpsas

    disc = DISCIPLINES["primary-care"]
    origin = resolve_origin("60601")
    raw = hrsa.read_csv(hpsa_csv)
    filtered, c = hrsa.filter_hpsas(raw, disc, min_score=21)
    opts = SearchOptions(origin)
    rank_hpsas(filtered, c, opts)
    sites = hrsa.active_sites(sites_csv)
    clinic = expand_sites(filtered, raw, c, sites, opts)
    return ranking.build_locations(
        origin=origin,
        openings=ranking.read_openings(examples / "openings.csv"),
        clinic_sites=clinic,
        profiles=json.loads((examples / "employer_profiles.json").read_text()),
        hpsa=ranking.load_designated(raw, disc),
        sites=sites,
        weights=W,
        credential="DO",
    )


def test_build_locations(built):
    assert [x["total"] for x in built] == sorted((x["total"] for x in built), reverse=True)
    by_name = {x["name"]: x for x in built}
    top = by_name["Example Community Health & Wellness: Family Medicine Physician"]
    assert built[0] is top
    assert top["hpsa_score"] == 22 and top["hpsa_basis"].startswith("facility")
    assert top["rating"] == 3.9 and "Posting accepts DO" in top["pros"]
    area = by_name["Sample Medical Group: Primary Care Physician"]
    assert area["hpsa_score"] == 21 and area["hpsa_basis"].startswith("area HPSA in Sangamon County")
    assert area["red_flags"] and area["points"]["Red flags"] == -3
    none = by_name["Another Practice: Internal Medicine Physician"]
    assert none["hpsa_score"] is None and none["miles"] == pytest.approx(81, abs=6)
    assert any("DO acceptance: No" in c for c in none["cons"])
    school = [x for x in built if x["kind"] == "Clinic sites"]
    assert len(school) == 1 and "1 school-based site in Evanston" in school[0]["name"]
    assert sum(x["kind"] == "Clinic site" for x in built) == 2
    frame = ranking.locations_frame(built)
    assert len(frame) == len(built) and "pts HPSA score" in frame.columns
