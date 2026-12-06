from backend.geo import haversine_km, point_in_bbox


def test_haversine_distance_sanity():
    assert 110 <= haversine_km(0, 0, 0, 1) <= 112


def test_point_in_zone():
    zone = {"min_lat": 9, "max_lat": 10, "min_lon": 72, "max_lon": 73}
    assert point_in_bbox(9.5, 72.5, zone)
    assert not point_in_bbox(11, 72.5, zone)
