from shorecast.sources.fishbase import parse_country_list, parse_species, spawning_months


def test_spawning_range_expands():
    assert spawning_months("Spawning happens generally from October to December, with peaks.") == \
        ["October", "November", "December"]


def test_spawning_none_when_no_months():
    assert spawning_months("Nothing seasonal here.") is None


def test_parse_species_extracts_depth_and_temp():
    html = """<html><head><title>Sparus aurata, Gilthead seabream : fisheries</title></head><body>
    <p>Environment: Marine; brackish; demersal; depth range 1 - 150 m (Ref. 1), usually 1 - 30 m (Ref. 2). Subtropical; 8°C - 24°C</p>
    <p>Distribution</p><p>Eastern Atlantic and the Mediterranean.</p>
    <p>Spawning</p><p>Spawning from October to December.</p><p>Eggs</p>
    </body></html>"""
    out = parse_species("Sparus-aurata", html)
    assert out["scientific_name"] == "Sparus aurata"
    assert out["depth_min_m"] == 1.0 and out["depth_max_m"] == 150.0
    assert out["depth_typical_max_m"] == 30.0
    assert out["temp_min_c"] == 8.0 and out["temp_max_c"] == 24.0
    assert out["spawning_months"] == ["October", "November", "December"]


def test_parse_species_leaves_missing_fields_as_none():
    html = "<html><head><title>X y, Some fish : fisheries</title></head><body><p>Environment: Marine; pelagic</p></body></html>"
    out = parse_species("X-y", html)
    assert out["depth_min_m"] is None and out["temp_min_c"] is None


def test_country_row_parsing():
    html = ("<html><body><table>"
            "<tr><td>Africa</td></tr><tr><td>Egypt</td></tr><tr><td>EGY</td></tr>"
            "<tr><td>native</td></tr><tr><td>Present</td></tr><tr><td>Saltwater</td></tr>"
            "</table></body></html>")
    row = parse_country_list(html)
    assert row["country"] == "Egypt" and row["status"] == "native"
