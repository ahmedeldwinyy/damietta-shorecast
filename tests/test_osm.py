import math

from shorecast.sources.osm import bearing_deg, local_tangent_bearing, shore_orientation


def test_bearing_cardinal():
    assert bearing_deg(0, 0, 0, 1) == 0.0          # north
    assert abs(bearing_deg(0, 0, 1, 0) - 90.0) < 1e-6  # east


def test_tangent_of_an_east_west_line_is_90():
    pts = [(31.84 + i * 0.001, 31.52) for i in range(5)]
    b = local_tangent_bearing(pts)
    assert min(abs(b - 90), abs(b - 270)) < 1.0


def test_seaward_normal_is_right_of_way_direction():
    # a coastline way running west (bearing ~270): water on the right is north
    geom = [{"lon": 31.860 - i * 0.001, "lat": 31.5226} for i in range(10)]
    payload = {"elements": [{"type": "way", "id": 1, "tags": {"natural": "coastline"}, "geometry": geom}]}
    out = shore_orientation(payload, 31.5225, 31.858, window_m=2000)
    assert abs(out["seaward_bearing_deg"] - 0.0) < 20 or abs(out["seaward_bearing_deg"] - 360.0) < 20
