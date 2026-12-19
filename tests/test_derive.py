import math

import numpy as np
import pandas as pd
import pytest

from shorecast.derive import angle_diff, build_frame, wave_power_kw_m


def payload(hours=3):
    t = pd.date_range("2026-01-01", periods=hours, freq="h", tz="UTC").strftime("%Y-%m-%dT%H:%M").tolist()
    return {
        "hourly": {"time": t,
                   "temperature_2m": [15.0] * hours, "relative_humidity_2m": [70.0] * hours,
                   "precipitation": [0.0] * hours, "cloud_cover": [20.0] * hours,
                   "pressure_msl": [1015.0] * hours, "wind_speed_10m": [18.0] * hours,
                   "wind_direction_10m": [12.0] * hours, "wind_gusts_10m": [25.0] * hours},
        "daily": {"time": ["2026-01-01"], "sunrise": ["2026-01-01T04:50"], "sunset": ["2026-01-01T15:10"]},
    }


def test_wave_power_formula():
    hs, t = pd.Series([1.0]), pd.Series([10.0])
    expected = 1025 * 9.81 ** 2 * 1.0 ** 2 * 10.0 / (64 * math.pi) / 1000
    assert wave_power_kw_m(hs, t).iloc[0] == pytest.approx(expected)


def test_wind_onshore_component_uses_the_seaward_bearing():
    df = build_frame(payload(), None, "Africa/Cairo", seaward_bearing=12.0)
    # wind FROM 12 deg with the sea to 12 deg is fully onshore
    assert df["wind_onshore"].iloc[0] == pytest.approx(1.0, abs=1e-6)
    df2 = build_frame(payload(), None, "Africa/Cairo", seaward_bearing=192.0)
    assert df2["wind_onshore"].iloc[0] == pytest.approx(-1.0, abs=1e-6)


def test_local_time_and_sun_flags():
    df = build_frame(payload(hours=24), None, "Africa/Cairo", seaward_bearing=12.0)
    assert df["local_time"].iloc[0] == "2026-01-01 02:00"      # UTC+2 in January
    assert df["dawn"].sum() >= 1 and df["dusk"].sum() >= 1


def test_angle_diff_wraps():
    assert angle_diff(350, 10) == 20
    assert angle_diff(10, 350) == 20
