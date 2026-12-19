from shorecast.species import SHORE_REACHABLE_MAX_DEPTH_M, Species


def test_shore_reachable_uses_depth_min():
    s = Species(slug="x", guild="surf", note="", facts={"depth_min_m": 0.0})
    assert s.shore_reachable
    s2 = Species(slug="y", guild="surf", note="", facts={"depth_min_m": 15.0})
    assert not s2.shore_reachable
    s3 = Species(slug="z", guild="surf", note="", facts={"depth_min_m": None})
    assert not s3.shore_reachable
    assert "unknown" in s3.shore_verdict


def test_threshold_is_documented():
    assert SHORE_REACHABLE_MAX_DEPTH_M == 5.0
