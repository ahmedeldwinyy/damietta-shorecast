import numpy as np
import pandas as pd

from shorecast.windows import find_windows


def scored(scores):
    idx = pd.date_range("2026-01-01", periods=len(scores), freq="h", tz="UTC")
    return pd.DataFrame({"score": scores, "unsafe": [False] * len(scores),
                         "wave_height": [0.5] * len(scores),
                         "wind_gusts_10m": [10.0] * len(scores),
                         "sea_surface_temperature": [20.0] * len(scores),
                         "wind_direction_10m": [12.0] * len(scores),
                         "local_time": [t.strftime("%Y-%m-%d %H:%M") for t in idx]}, index=idx)


def test_finds_one_run():
    df = find_windows(scored([50, 70, 70, 50, 50]), threshold=65, min_hours=2)
    assert len(df) == 1 and int(df.iloc[0]["hours"]) == 2


def test_merges_one_hour_gap():
    df = find_windows(scored([70, 70, 60, 70, 70]), threshold=65, min_hours=2, merge_gap_hours=1)
    assert len(df) == 1 and int(df.iloc[0]["hours"]) == 5


def test_drops_short_runs():
    df = find_windows(scored([70, 50, 70, 50]), threshold=65, min_hours=2, merge_gap_hours=0)
    assert df.empty


def test_unsafe_hours_are_never_in_a_window():
    s = scored([90, 90, 90])
    s.loc[s.index[1], "unsafe"] = True
    df = find_windows(s, threshold=65, min_hours=2, merge_gap_hours=0)
    assert df.empty
