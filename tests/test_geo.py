import pytest

from hpsa_finder.geo import Point, city_point, county_point, haversine_miles, resolve_origin, zip_point


def test_haversine_known_distance():
    nyc, la = (40.7128, -74.0060), (34.0522, -118.2437)
    assert haversine_miles(nyc, la) == pytest.approx(2446, abs=5)
    assert haversine_miles(Point(*nyc), Point(*nyc)) == 0


def test_zip_point():
    p = zip_point("60601")
    assert p.lat == pytest.approx(41.88, abs=0.1) and "Chicago" in p.label
    assert zip_point("60601-1234") == p
    assert zip_point("00000") is None
    assert zip_point("abc") is None
    assert zip_point(None) is None


def test_county_and_city_points():
    assert county_point("Cook County, IL", "IL").lat == pytest.approx(41.8, abs=0.5)
    assert county_point("Cook", "IL") is not None
    assert county_point("Nowhere", "IL") is None
    p, county = city_point("chicago", "il")
    assert p is not None and county == "Cook County"
    assert city_point("Not A City", "IL") == (None, "")


@pytest.mark.parametrize("text", ["90210", " 10001 ", "41.88,-87.63", "41.88, -87.63", "Denver, CO", "anchorage, ak"])
def test_resolve_origin_accepts(text):
    p = resolve_origin(text)
    assert -90 <= p.lat <= 90 and p.label


@pytest.mark.parametrize("text", ["", "00000", "123", "Atlantis, ZZ", "95,10", "somewhere"])
def test_resolve_origin_rejects(text):
    with pytest.raises(ValueError):
        resolve_origin(text)
