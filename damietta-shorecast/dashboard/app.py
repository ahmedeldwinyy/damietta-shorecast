"""Streamlit dashboard. Reads the built SQLite database only; it never downloads anything.

The first screen answers one question in five seconds - is today good, when should I go,
what is the sea doing, is it safe - and everything technical lives in the tabs below it.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "db" / "shorecast.sqlite"
sys.path.insert(0, str(ROOT / "src"))

st.set_page_config(page_title="Damietta shore fishing", layout="wide")

VERDICTS = {
    "excellent": ("EXCELLENT", "#0f7b3f"),
    "good": ("GOOD", "#2e8b57"),
    "fair": ("FAIR", "#b8860b"),
    "poor": ("POOR", "#b35c00"),
    "bad": ("BAD", "#a11b1b"),
}


@st.cache_data(ttl=300)
def load(sql: str, params=None) -> pd.DataFrame:
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(sql, con, params=params)
    con.close()
    return df


def _human(stamp) -> str:
    try:
        d = datetime.fromisoformat(str(stamp)[:16])
    except ValueError:
        return str(stamp)
    return f"{d:%a %d %b, %H:%M}"


def headline(fc: pd.DataFrame, windows: pd.DataFrame, bands: list):
    """Return (current hour, verdict word, peak score, best window, next-24h frame)."""
    fc = fc.copy()
    fc["local_time"] = pd.to_datetime(fc["local_time"])
    now = pd.Timestamp.now(tz="Africa/Cairo").tz_localize(None)
    ahead = fc[fc["local_time"] >= now]
    if ahead.empty:
        ahead = fc
    current = ahead.iloc[0]
    horizon = ahead[ahead["local_time"] <= now + timedelta(hours=24)]
    if horizon.empty:
        horizon = ahead.head(24)
    peak = float(pd.to_numeric(horizon["score_base"], errors="coerce").max() or 0)
    verdict = "bad"
    for cut, name in bands:
        if peak >= cut:
            verdict = name
            break

    best = None
    if windows is not None and not windows.empty:
        w = windows.copy()
        w["start"] = pd.to_datetime(w["start_local"])
        soon = w[(w["start"] >= now - timedelta(hours=1)) & (w["start"] <= now + timedelta(hours=24))]
        pool = soon if not soon.empty else w[w["start"] >= now - timedelta(hours=1)]
        if not pool.empty:
            best = pool.sort_values("mean_score", ascending=False).iloc[0]
    return current, verdict, peak, best, horizon


def main():
    meta = json.loads((ROOT / "results" / "build.json").read_text())
    bands = meta.get("band_cuts", [])

    fc = load("SELECT * FROM hourly WHERE series='forecast' ORDER BY local_time")
    windows = load("SELECT * FROM windows ORDER BY mean_score DESC")
    current, verdict, peak, best, horizon = headline(fc, windows, bands)
    label, colour = VERDICTS.get(verdict, VERDICTS["fair"])

    st.title("Is today good for fishing here?")
    st.caption(f"Damietta beach, Egypt - {meta['spot']['lat']}, {meta['spot']['lon']} - "
               f"{meta['history_rows']:,} hours of weather and wave data behind the scale")

    st.markdown(
        f"<div style='padding:16px 22px;border-radius:12px;background:{colour};color:#fff'>"
        f"<div style='font-size:46px;font-weight:700;line-height:1.05'>{label}</div>"
        f"<div style='font-size:17px;opacity:.95'>Best hour in the next 24 h scores {peak:.0f}/100 "
        f"on this beach's own scale</div></div>",
        unsafe_allow_html=True,
    )

    if best is not None:
        st.markdown(f"#### Best time to go: {_human(best['start_local'])} to {_human(best['end_local'])}"
                    f"  ({int(best['hours'])} h, average score {best['mean_score']:.0f})")
    else:
        st.markdown("#### No good window in the next 24 hours")

    unsafe_next = int(pd.to_numeric(horizon.get("unsafe", 0), errors="coerce").fillna(0).sum())
    if bool(current.get("unsafe")):
        st.error(f"Not safe right now: {current.get('gate_reason')}")
    elif unsafe_next:
        st.warning(f"Safe right now, but {unsafe_next} hour(s) in the next 24 h cross a safety gate.")
    else:
        st.success("Safe: no safety gate is triggered in the next 24 hours.")

    c1, c2, c3, c4 = st.columns(4)
    hs = current.get("wave_height")
    c1.metric("Waves", f"{hs:.2f} m" if pd.notna(hs) else "no data",
              f"{current['wave_period']:.1f} s period" if pd.notna(current.get("wave_period")) else None)
    wind_kmh = float(current.get("wind_speed_ms") or 0) * 3.6
    c2.metric("Wind", f"{wind_kmh:.0f} km/h",
              "onshore" if float(current.get("wind_onshore") or 0) > 0 else "not onshore")
    sst = current.get("sea_surface_temperature")
    c3.metric("Water", f"{sst:.1f} C" if pd.notna(sst) else "no data")
    tide = current.get("tide_range_12h_m")
    if pd.isna(tide):
        tide_series = pd.to_numeric(fc["tide_range_12h_m"], errors="coerce").dropna()
        tide = tide_series.iloc[0] if not tide_series.empty else None
    c4.metric("Tide range (12 h)", f"{tide:.2f} m" if tide is not None and pd.notna(tide) else "no data")

    st.caption("Water depth is not modelled - there is no bathymetry for this beach. "
               "The score is a conditions index against this spot's own record, not a catch probability.")

    with st.expander("Same summary as plain text (for copying)"):
        from shorecast.brief import build_brief
        st.code("\n".join(build_brief()), language="text")

    tab_fc, tab_clim, tab_species, tab_data = st.tabs(
        ["Next 7 days", "Climatology", "Species", "Data & rules"])

    with tab_fc:
        fc2 = fc.copy()
        fc2["local_time"] = pd.to_datetime(fc2["local_time"])
        guild = st.radio("Score weights", ["base", "surf", "structure", "pelagic", "estuary"], horizontal=True)
        st.line_chart(fc2.set_index("local_time")[[f"score_{guild}", "wave_height", "wind_gusts_10m"]])
        st.subheader("Ranked windows")
        st.dataframe(windows, width="stretch")
        if not windows.empty:
            top = windows.iloc[0]
            st.success(f"Best: {top['start_local']} to {top['end_local']} local, {int(top['hours'])} h, "
                       f"mean score {top['mean_score']:.1f}, Hs {top['mean_wave_height_m']} m")

    with tab_clim:
        m = load("SELECT month, AVG(wave_height) hs, AVG(sea_surface_temperature) sst, "
                 "AVG(score_base) score, AVG(unsafe) unsafe FROM hourly WHERE series='history' GROUP BY month")
        st.subheader("Monthly means")
        st.bar_chart(m.set_index("month")[["hs", "sst"]])
        st.line_chart(m.set_index("month")[["score", "unsafe"]])
        bands_df = load("SELECT band_base, COUNT(*) n FROM hourly WHERE series='history' GROUP BY 1")
        st.bar_chart(bands_df.set_index("band_base"))

    with tab_species:
        sp = load("SELECT * FROM species ORDER BY shore_reachable DESC, guild")
        st.dataframe(sp, width="stretch")
        st.caption("Facts from FishBase; guild and shore-reachable flag are the author's classification.")

    with tab_data:
        st.subheader("Sources")
        st.dataframe(load("SELECT key, name, kind, resolution, status, bytes, substr(sha256,1,16) sha FROM sources"), width="stretch")
        st.subheader("Rules")
        st.dataframe(load("SELECT * FROM rules"), width="stretch")
        st.subheader("Validation")
        st.dataframe(load('SELECT id, "pass", value, statement FROM validation'), width="stretch")
        st.warning("No catch record exists for this beach. The score is a conditions index, not a catch probability.")


main()
