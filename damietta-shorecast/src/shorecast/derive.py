"""Turn cached Open-Meteo responses into one hourly frame with derived features.

Units are kept explicit in column names. Every derived quantity is either a standard
formula (wave power, angle between wind and shore) or a documented index (clarity).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

RHO_SEAWATER = 1025.0   # kg/m3
G = 9.81                # m/s2


def _hourly_frame(payload: dict, prefix: str = "") -> pd.DataFrame:
    hourly = payload["hourly"]
    df = pd.DataFrame({k: v for k, v in hourly.items() if k != "time"})
    df.index = pd.to_datetime(hourly["time"], utc=True)
    df.index.name = "utc_time"
    df = df.sort_index()
    if prefix:
        df.columns = [f"{prefix}{c}" for c in df.columns]
    return df


def _daily_sun(payload: dict) -> pd.DataFrame:
    daily = payload.get("daily") or {}
    if "sunrise" not in daily:
        return pd.DataFrame(columns=["date", "sunrise_utc", "sunset_utc"])
    df = pd.DataFrame({
        "date": daily["time"],
        "sunrise_utc": pd.to_datetime(daily["sunrise"], utc=True),
        "sunset_utc": pd.to_datetime(daily["sunset"], utc=True),
    })
    return df.set_index("date")


def wave_power_kw_m(hs_m: pd.Series, period_s: pd.Series) -> pd.Series:
    """Deep-water wave energy flux: P[kW/m] = rho*g^2*Hs^2*T/(64*pi) ~= 0.4906*Hs^2*T."""
    return (RHO_SEAWATER * G ** 2 / (64 * math.pi)) * hs_m ** 2 * period_s / 1000.0


def angle_diff(a_deg, b_deg):
    d = np.abs((np.asarray(a_deg) - np.asarray(b_deg)) % 360.0)
    return np.minimum(d, 360.0 - d)


def build_frame(weather: dict, marine: dict | None, tz: str,
                seaward_bearing: float) -> pd.DataFrame:
    df = _hourly_frame(weather)
    if marine is not None:
        m = _hourly_frame(marine)
        df = df.join(m, how="left")

    local = df.index.tz_convert(tz)
    df["local_time"] = local.strftime("%Y-%m-%d %H:%M")
    df["local_date"] = local.strftime("%Y-%m-%d")
    df["local_hour"] = local.hour
    df["month"] = local.month
    df["year"] = local.year

    # sun times
    sun = _daily_sun(weather)
    if not sun.empty:
        sun = sun.copy()
        sun["local_date"] = pd.to_datetime(sun.index).strftime("%Y-%m-%d")
        sun = sun.set_index("local_date")
        sr = df["local_date"].map(sun["sunrise_utc"])
        ss = df["local_date"].map(sun["sunset_utc"])
        sr = pd.to_datetime(sr, utc=True, errors="coerce")
        ss = pd.to_datetime(ss, utc=True, errors="coerce")
        df["sunrise_utc"] = sr
        df["sunset_utc"] = ss
        mins_from_sunrise = (df.index - sr).dt.total_seconds() / 60.0
        mins_to_sunset = (ss - df.index).dt.total_seconds() / 60.0
        df["dawn"] = (mins_from_sunrise >= -30) & (mins_from_sunrise <= 120)
        df["dusk"] = (mins_to_sunset >= -120) & (mins_to_sunset <= 30)
        df["is_day"] = (mins_from_sunrise > 0) & (mins_to_sunset > 0)
    else:
        df["dawn"] = df["dusk"] = False
        df["is_day"] = True

    # wind relative to the shore
    df["wind_speed_ms"] = df["wind_speed_10m"] / 3.6
    df["gust_ms"] = df["wind_gusts_10m"] / 3.6
    rel = np.radians(df["wind_direction_10m"].astype(float) - seaward_bearing)
    df["wind_onshore"] = np.cos(rel)          # +1 wind coming straight off the sea
    df["wind_cross"] = np.sin(rel)            # +-1 wind along the shore
    df["wind_shore_angle_deg"] = angle_diff(df["wind_direction_10m"], seaward_bearing)

    # sea state
    if "wave_height" in df:
        df["wave_power_kw_m"] = wave_power_kw_m(df["wave_height"], df["wave_period"])
        df["wave_shore_angle_deg"] = angle_diff(df["wave_direction"], seaward_bearing)
    else:
        df["wave_power_kw_m"] = np.nan
        df["wave_shore_angle_deg"] = np.nan

    # rain accumulations and pressure trend
    df["rain_24h_mm"] = df["precipitation"].rolling("24h", min_periods=12).sum()
    df["rain_48h_mm"] = df["precipitation"].rolling("48h", min_periods=24).sum()
    df["pressure_trend_3h_hpa"] = df["pressure_msl"] - df["pressure_msl"].shift(3)

    # tide (forecast only; historical requests return null)
    if "sea_level_height_msl" in df:
        # an inland point returns nulls here; coerce so rolling/diff stay numeric
        s = pd.to_numeric(df["sea_level_height_msl"], errors="coerce")
        df["tide_range_12h_m"] = s.rolling("12h", min_periods=6).max() - s.rolling("12h", min_periods=6).min()
        df["tide_rate_m_h"] = s.diff()
    else:
        df["tide_range_12h_m"] = np.nan
        df["tide_rate_m_h"] = np.nan

    return df


def data_quality(df: pd.DataFrame) -> dict:
    """Coverage of each input, so the report can say what the frame actually contains."""
    def cov(col):
        if col not in df:
            return {"present": False}
        s = df[col]
        return {"present": True, "non_null": int(s.notna().sum()), "rows": int(len(s)),
                "coverage_pct": round(100.0 * s.notna().mean(), 2)}

    return {c: cov(c) for c in ["wave_height", "wave_period", "sea_surface_temperature",
                                "sea_level_height_msl", "wind_speed_10m", "pressure_msl",
                                "precipitation", "ocean_current_velocity"]}
