import numpy as np
import pandas as pd
import pytest

from shorecast.config import GATES, GUILD_WAVE_BAND, WEIGHTS
from shorecast.scoring import (_band, band, castability, components, gates,
                               sea_state, set_band_cuts, weighted_score)


def frame(**over):
    n = len(next(iter(over.values()))) if over else 3
    base = {
        "wind_speed_ms": [2.0] * n, "wind_cross": [0.0] * n, "wind_gusts_10m": [10.0] * n,
        "wave_height": [0.6] * n, "wave_period": [6.0] * n, "wave_power_kw_m": [1.0] * n,
        "sea_surface_temperature": [22.0] * n, "rain_48h_mm": [0.0] * n,
        "pressure_trend_3h_hpa": [0.0] * n, "precipitation": [0.0] * n,
        "dawn": [False] * n, "dusk": [False] * n, "is_day": [True] * n,
    }
    base.update(over)
    return pd.DataFrame(base, index=pd.date_range("2026-01-01", periods=n, freq="h", tz="UTC"))


def test_band_inside_and_outside():
    out = _band(np.array([0.0, 0.5, 1.0, 1.6, 2.4]), 0.45, 1.2, 0.0, 2.4)
    assert out[1] == 100 and out[2] == 100
    assert out[0] == 0 and out[4] == 0
    assert 0 < out[3] < 100


def test_castability_falls_with_wind():
    df = frame(wind_speed_ms=[2.0, 5.0, 9.0, 13.0])
    s = castability(df).to_numpy()
    assert s[0] > s[1] > s[2] > s[3]


def test_sea_state_peaks_inside_the_band():
    lo, hi = GUILD_WAVE_BAND["surf"]
    mid = (lo + hi) / 2
    df = frame(wave_height=[0.05, mid, hi * 1.9])
    s = sea_state(df, "surf").to_numpy()
    assert s[1] > s[0] and s[1] > s[2]


def test_gate_overrides_score():
    df = frame(wind_gusts_10m=[GATES["gust_kmh"]["value"] + 1])
    g = gates(df)
    assert bool(g["unsafe"].iloc[0]) is True
    comp = components(df, "surf")
    total = weighted_score(comp, WEIGHTS)
    assert total.iloc[0] > 0  # the components alone do not know about the gate
    # score_frame is what applies it
    from shorecast.scoring import score_frame
    assert score_frame(df, "base")["score"].iloc[0] == 0.0


def test_weights_renormalise_when_a_component_is_missing():
    comp = pd.DataFrame({"castability": [100.0], "sea_state": [100.0], "clarity": [np.nan],
                         "thermal": [np.nan], "light": [100.0], "pressure": [np.nan]})
    s = weighted_score(comp, WEIGHTS).iloc[0]
    assert s == pytest.approx(100.0)


def test_bands_follow_cuts():
    set_band_cuts([(80, "excellent"), (65, "good"), (50, "fair"), (35, "poor")])
    assert band(85) == "excellent" and band(70) == "good" and band(51) == "fair"
    assert band(40) == "poor" and band(10) == "bad"
