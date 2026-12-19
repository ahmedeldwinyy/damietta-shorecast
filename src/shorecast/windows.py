"""Contiguous good-hour windows, and their ranking."""
from __future__ import annotations

import numpy as np
import pandas as pd


def find_windows(scored: pd.DataFrame, threshold: float = 65.0, min_hours: int = 2,
                 merge_gap_hours: int = 1) -> pd.DataFrame:
    ok = (scored["score"] >= threshold) & (~scored["unsafe"].fillna(False))
    ok = ok.to_numpy()
    idx = scored.index
    runs = []
    start = None
    for i, v in enumerate(ok):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(ok) - 1))

    merged = []
    for a, b in runs:
        if merged and a - merged[-1][1] - 1 <= merge_gap_hours:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))

    rows = []
    for a, b in merged:
        if b - a + 1 < min_hours:
            continue
        seg = scored.iloc[a:b + 1]
        rows.append({
            "start_utc": idx[a],
            "end_utc": idx[b] + pd.Timedelta(hours=1),
            "hours": int(b - a + 1),
            "mean_score": round(float(seg["score"].mean()), 1),
            "max_score": round(float(seg["score"].max()), 1),
            "min_score": round(float(seg["score"].min()), 1),
            "mean_wave_height_m": None if seg["wave_height"].isna().all() else round(float(seg["wave_height"].mean()), 2),
            "max_gust_kmh": None if seg["wind_gusts_10m"].isna().all() else round(float(seg["wind_gusts_10m"].max()), 1),
            "mean_sst_c": None if seg["sea_surface_temperature"].isna().all() else round(float(seg["sea_surface_temperature"].mean()), 1),
            "dominant_wind": _sector(float(seg["wind_direction_10m"].mean())),
            "start_local": seg["local_time"].iloc[0],
            "end_local": seg["local_time"].iloc[-1],
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["mean_score", "hours"], ascending=False).reset_index(drop=True)


def _sector(deg: float) -> str:
    dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
            "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return dirs[int((deg % 360) / 22.5 + 0.5) % 16]
