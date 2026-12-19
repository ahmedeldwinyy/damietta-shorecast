"""Streamlit dashboard. Reads the built SQLite database only; it never downloads anything."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "db" / "shorecast.sqlite"
sys.path.insert(0, str(ROOT / "src"))

st.set_page_config(page_title="Damietta shore fishing", layout="wide")


@st.cache_data(ttl=300)
def load(sql: str, params=None) -> pd.DataFrame:
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(sql, con, params=params)
    con.close()
    return df


def main():
    st.title("Shore-fishing conditions: Damietta beach")
    meta = json.loads((ROOT / "results" / "build.json").read_text())
    st.caption(f"{meta['spot']['lat']}, {meta['spot']['lon']} - seaward bearing "
               f"{meta['shore']['seaward_bearing_deg']} deg - history {meta['history_start'][:10]} to {meta['history_end'][:10]}")

    tab_fc, tab_clim, tab_species, tab_data = st.tabs(["Next 7 days", "Climatology", "Species", "Data & rules"])

    with tab_fc:
        fc = load("SELECT * FROM hourly WHERE series='forecast' ORDER BY utc_time")
        fc["local_time"] = pd.to_datetime(fc["local_time"])
        guild = st.radio("Weights for", ["base", "surf", "structure", "pelagic", "estuary"], horizontal=True)
        col = f"score_{guild}"
        st.line_chart(fc.set_index("local_time")[[col, "wave_height", "wind_gusts_10m"]])
        w = load("SELECT * FROM windows ORDER BY mean_score DESC")
        st.subheader("Ranked windows")
        st.dataframe(w, width="stretch")
        if not w.empty:
            best = w.iloc[0]
            st.success(f"Best: {best['start_local']} to {best['end_local']} local, {int(best['hours'])} h, "
                       f"mean score {best['mean_score']:.1f}, Hs {best['mean_wave_height_m']} m")

    with tab_clim:
        m = load("SELECT month, AVG(wave_height) hs, AVG(sea_surface_temperature) sst, "
                 "AVG(score_base) score, AVG(unsafe) unsafe FROM hourly WHERE series='history' GROUP BY month")
        st.subheader("Monthly means")
        st.bar_chart(m.set_index("month")[["hs", "sst"]])
        st.line_chart(m.set_index("month")[["score", "unsafe"]])
        bands = load("SELECT band_base, COUNT(*) n FROM hourly WHERE series='history' GROUP BY 1")
        st.bar_chart(bands.set_index("band_base"))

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
