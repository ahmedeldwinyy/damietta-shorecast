"""The scoring model.

Each component returns 0-100. The total is a weighted mean over the components that
have data, with weights renormalised over the available ones, so a missing marine hour
does not silently become a zero. Hard safety gates override everything: a gated hour
scores 0 whatever the components say.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import BANDS, GATES, GUILD_CLARITY_BAND, GUILD_SST_BAND, GUILD_WAVE_BAND, GUILD_WEIGHTS, WEIGHTS

COMPONENTS = ["castability", "sea_state", "clarity", "thermal", "light", "pressure"]


def _band(x, lo, hi, zero_lo, zero_hi):
    """100 inside [lo, hi], falling linearly to 0 at zero_lo and zero_hi."""
    x = np.asarray(x, dtype=float)
    out = np.full(x.shape, np.nan)
    inside = (x >= lo) & (x <= hi)
    out[inside] = 100.0
    left = x < lo
    if zero_lo < lo:
        out[left] = np.clip(100.0 * (x[left] - zero_lo) / (lo - zero_lo), 0, 100)
    else:
        out[left] = 0.0
    right = x > hi
    if zero_hi > hi:
        out[right] = np.clip(100.0 * (zero_hi - x[right]) / (zero_hi - hi), 0, 100)
    else:
        out[right] = 0.0
    return out


def castability(df: pd.DataFrame) -> pd.Series:
    base = np.interp(df["wind_speed_ms"], [0, 4, 8, 12, 14], [100, 100, 70, 20, 0])
    return pd.Series(np.clip(base * (1 - 0.25 * np.abs(df["wind_cross"].fillna(0))), 0, 100), index=df.index)


def sea_state(df: pd.DataFrame, guild: str = "surf") -> pd.Series:
    lo, hi = GUILD_WAVE_BAND[guild]
    hs = df["wave_height"]
    score = _band(hs, lo, hi, 0.0, hi * 2)
    period = df["wave_period"]
    score = np.where((period >= 7) & (hs >= 0.6), np.minimum(score + 5, 100), score)
    score = np.where(period < 4, np.maximum(score - 10, 0), score)
    return pd.Series(score, index=df.index)


def clarity_index(df: pd.DataFrame) -> pd.Series:
    wp = np.clip(df["wave_power_kw_m"].fillna(0) / 8.0, 0, 1)
    wind = np.clip(df["wind_speed_ms"].fillna(0) / 12.0, 0, 1)
    rain = np.clip(df["rain_48h_mm"].fillna(0) / 20.0, 0, 1)
    return 100.0 * (1.0 - (0.5 * wp + 0.3 * wind + 0.2 * rain))


def clarity(df: pd.DataFrame, guild: str = "surf") -> pd.Series:
    lo, hi = GUILD_CLARITY_BAND[guild]
    return pd.Series(_band(clarity_index(df), lo, hi, 0.0, 100.0), index=df.index)


def thermal(df: pd.DataFrame, guild: str = "surf") -> pd.Series:
    lo, hi = GUILD_SST_BAND[guild]
    sst = df["sea_surface_temperature"]
    score = _band(sst, lo, hi, lo - 6.0, hi + 6.0)
    return pd.Series(np.where(sst.isna(), np.nan, score), index=df.index)


def light(df: pd.DataFrame) -> pd.Series:
    out = np.full(len(df), 40.0)
    out = np.where(~df["is_day"].to_numpy(), 55.0, out)
    out = np.where((df["dawn"] | df["dusk"]).to_numpy(), 100.0, out)
    return pd.Series(out, index=df.index)


def pressure(df: pd.DataFrame) -> pd.Series:
    t = df["pressure_trend_3h_hpa"]
    out = np.full(len(df), 50.0)
    out = np.where(t <= -1.5, 80.0, out)
    out = np.where((t > -1.5) & (t < -0.5), 65.0, out)
    out = np.where((t > 0.5) & (t < 1.5), 45.0, out)
    out = np.where(t >= 1.5, 40.0, out)
    out = np.where(t.isna(), np.nan, out)
    return pd.Series(out, index=df.index)


def components(df: pd.DataFrame, guild: str = "surf") -> pd.DataFrame:
    return pd.DataFrame({
        "castability": castability(df),
        "sea_state": sea_state(df, guild),
        "clarity": clarity(df, guild),
        "thermal": thermal(df, guild),
        "light": light(df),
        "pressure": pressure(df),
    }, index=df.index)


def gates(df: pd.DataFrame) -> pd.DataFrame:
    """Boolean gate columns plus a combined 'unsafe' flag and a reason string."""
    gust = df["wind_gusts_10m"]
    hs = df["wave_height"]
    rain = df["precipitation"]
    g = pd.DataFrame(index=df.index)
    g["gate_gust"] = gust >= GATES["gust_kmh"]["value"]
    g["gate_wave"] = hs >= GATES["wave_height_m"]["value"]
    g["gate_convective"] = (rain >= GATES["convective_mm"]["value"]) & (gust >= GATES["convective_gust_kmh"]["value"])
    g["unsafe"] = g[["gate_gust", "gate_wave", "gate_convective"]].fillna(False).any(axis=1)
    reasons = []
    for _, row in g.iterrows():
        r = []
        if row["gate_gust"]:
            r.append("gusts")
        if row["gate_wave"]:
            r.append("waves")
        if row["gate_convective"]:
            r.append("storm")
        reasons.append("+".join(r))
    g["gate_reason"] = reasons
    return g


def weighted_score(comp: pd.DataFrame, weights: dict) -> pd.Series:
    w = pd.Series(weights)
    w = w.reindex(comp.columns).fillna(0.0)
    mask = comp.notna()
    wmat = mask.mul(w, axis=1)
    denom = wmat.sum(axis=1)
    num = (comp.fillna(0) * wmat).sum(axis=1)
    score = np.where(denom > 0, num / denom.replace(0, np.nan), np.nan)
    return pd.Series(score, index=comp.index)


_BAND_CUTS: list[tuple[float, str]] = list(BANDS)


def set_band_cuts(cuts: list[tuple[float, str]]) -> None:
    """Bands are percentiles of this spot's own hourly record, not absolute standards.
    build.py fits them on the historical scores and calls this before labelling hours."""
    global _BAND_CUTS
    _BAND_CUTS = sorted(cuts, reverse=True)


def get_band_cuts() -> list[tuple[float, str]]:
    return list(_BAND_CUTS)


def band(score: float) -> str:
    if score is None or (isinstance(score, float) and np.isnan(score)):
        return "unknown"
    for cut, name in _BAND_CUTS:
        if score >= cut:
            return name
    return "bad"


def score_frame(df: pd.DataFrame, guild: str = "base") -> pd.DataFrame:
    weights = WEIGHTS if guild == "base" else GUILD_WEIGHTS[guild]
    comp = components(df, "surf" if guild == "base" else guild)
    g = gates(df)
    total = weighted_score(comp, weights)
    total = total.where(~g["unsafe"], 0.0)
    out = comp.copy()
    out["unsafe"] = g["unsafe"]
    out["gate_reason"] = g["gate_reason"]
    out["score"] = total
    out["band"] = [band(v) for v in total]
    for c in COMPONENTS:
        w = (weights.get(c, 0.0))
        out[f"contrib_{c}"] = out[c] * w
    return out


def score_all_guilds(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {g: score_frame(df, g) for g in ["base", *GUILD_WEIGHTS.keys()]}
