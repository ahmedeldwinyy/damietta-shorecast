"""Charts. Every number plotted comes from the SQLite build; nothing is hand-entered."""
from __future__ import annotations

import json
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
BAND_COLORS = {"excellent": "#1b7f3b", "good": "#7fb069", "fair": "#e8c547", "poor": "#e08b4b", "bad": "#b23a48"}


def _db() -> sqlite3.Connection:
    return sqlite3.connect(config.DB_PATH)


def _meta() -> dict:
    return json.loads((config.RESULTS / "build.json").read_text())


def chart_climatology(out=None):
    con = _db()
    df = pd.read_sql_query(
        "SELECT month, wave_height, sea_surface_temperature, score_base, band_base, unsafe "
        "FROM hourly WHERE series='history'", con)
    con.close()
    meta = _meta()
    cuts = {name: cut for cut, name in meta["band_cuts"]}
    good_cut = cuts["good"]

    fig, axes = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True,
                             gridspec_kw={"height_ratios": [1.1, 1]})
    ax = axes[0]
    g = df.dropna(subset=["wave_height"]).groupby("month")["wave_height"]
    med, q1, q3 = g.median(), g.quantile(0.25), g.quantile(0.75)
    ax.bar(med.index, med.values, color="#4a7fa5", width=0.62, label="median significant wave height")
    ax.vlines(med.index, q1.values, q3.values, color="#22313f", lw=1.2, label="interquartile range")
    ax.set_ylabel("Hs (m)")
    ax2 = ax.twinx()
    sst = df.dropna(subset=["sea_surface_temperature"]).groupby("month")["sea_surface_temperature"].median()
    ax2.plot(sst.index, sst.values, color="#c0392b", marker="o", lw=2, label="median sea-surface temperature")
    ax2.set_ylabel("SST (°C)", color="#c0392b")
    ax2.tick_params(axis="y", colors="#c0392b")
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(MONTHS)
    ax.set_title(f"Monthly sea state and water temperature at the spot, {meta['history_start'][:10]} to {meta['history_end'][:10]}")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8, framealpha=0.9)
    ax.grid(alpha=0.25)

    ax = axes[1]
    share = df.groupby("month").apply(
        lambda d: 100.0 * ((d["score_base"] >= good_cut) & (d["unsafe"] == 0)).mean(), include_groups=False)
    unsafe_share = df.groupby("month")["unsafe"].mean() * 100.0
    ax.bar(share.index, share.values, color="#7fb069", width=0.62, label=f"share of hours in the good or excellent band (score >= {good_cut:.0f})")
    ax.plot(unsafe_share.index, unsafe_share.values, color="#b23a48", marker="o", lw=2, label="share of gated (unsafe) hours")
    ax.set_ylabel("% of hours")
    ax.set_xlabel("month")
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(MONTHS)
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    out = out or (config.RESULTS / "01_monthly_climatology.png")
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out


def chart_forecast(out=None):
    con = _db()
    df = pd.read_sql_query(
        "SELECT local_time, wave_height, wind_gusts_10m, score_base, band_base, unsafe, gate_reason "
        "FROM hourly WHERE series='forecast' ORDER BY utc_time", con)
    win = pd.read_sql_query("SELECT * FROM windows ORDER BY start_local", con)
    con.close()
    df["t"] = pd.to_datetime(df["local_time"])
    meta = _meta()

    fig, axes = plt.subplots(2, 1, figsize=(12, 7.2), sharex=True,
                             gridspec_kw={"height_ratios": [1, 1.15]})
    ax = axes[0]
    ax.plot(df["t"], df["wave_height"], color="#1f6f8b", lw=2.2, label="significant wave height (m)")
    ax.set_ylabel("Hs (m)", color="#1f6f8b")
    ax.tick_params(axis="y", colors="#1f6f8b")
    ax.grid(alpha=0.25)
    axb = ax.twinx()
    axb.plot(df["t"], df["wind_gusts_10m"], color="#8e44ad", lw=1.4, alpha=0.85, label="wind gusts (km/h)")
    axb.set_ylabel("gusts (km/h)", color="#8e44ad")
    axb.tick_params(axis="y", colors="#8e44ad")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = axb.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)
    ax.set_title(f"Seven-day outlook at the spot: sea state, gusts, and the fishing-window score ({meta['forecast_start'][:10]} to {meta['forecast_end'][:10]})")

    ax = axes[1]
    ax.plot(df["t"], df["score_base"], color="#111", lw=1.6, label="score")
    width = pd.Timedelta(hours=1)
    for band, color in BAND_COLORS.items():
        m = (df["band_base"] == band).to_numpy()
        if m.any():
            ax.bar(df["t"][m], np.full(m.sum(), 7.0), bottom=0, width=width, color=color,
                   align="edge", label=band)
    gated = (df["unsafe"] == 1).to_numpy()
    if gated.any():
        ax.bar(df["t"][gated], np.full(gated.sum(), 100.0), bottom=0, width=width, color="#b23a48",
               alpha=0.15, align="edge", label="gated (unsafe)")
    for _, w in win.iterrows():
        s, e = pd.to_datetime(w["start_local"]), pd.to_datetime(w["end_local"])
        ax.axvspan(s, e, facecolor="none", edgecolor="#111", lw=1.0, linestyle="--", alpha=0.6)
        ax.annotate(f"{int(w['hours'])}h", (s + (e - s) / 2, 92), ha="center", fontsize=7)
    ax.set_ylim(0, 100)
    ax.set_ylabel("score (0-100)")
    ax.legend(fontsize=7, ncol=6, loc="lower center", bbox_to_anchor=(0.5, 1.02), frameon=False)
    ax.grid(alpha=0.25)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d\n%H:%M"))
    ax.set_xlabel("local time (Africa/Cairo), dashed boxes = ranked windows")
    fig.tight_layout()
    out = out or (config.RESULTS / "02_forecast_windows.png")
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out


def chart_decomposition(out=None):
    con = _db()
    win = pd.read_sql_query("SELECT * FROM windows ORDER BY mean_score DESC, hours DESC LIMIT 1", con)
    if win.empty:
        con.close()
        return None
    w = win.iloc[0]
    df = pd.read_sql_query(
        "SELECT local_time, w_castability, w_sea_state, w_clarity, w_thermal, w_light, w_pressure, score_base "
        "FROM hourly WHERE series='forecast' AND local_time >= ? AND local_time < ? ORDER BY utc_time",
        con, params=(w["start_local"], w["end_local"]))
    con.close()
    df["t"] = pd.to_datetime(df["local_time"])
    comps = ["w_castability", "w_sea_state", "w_clarity", "w_thermal", "w_light", "w_pressure"]
    labels = ["castability (wind)", "sea state (waves)", "clarity", "water temperature", "light", "pressure trend"]
    colors = ["#2c7da0", "#1b7f3b", "#8a6f3e", "#c0392b", "#f1c40f", "#7f8c8d"]
    fig, ax = plt.subplots(figsize=(11, 4.8))
    bottom = np.zeros(len(df))
    for c, lab, col in zip(comps, labels, colors):
        vals = df[c].fillna(0).to_numpy()
        ax.bar(df["t"], vals, bottom=bottom, color=col, width=0.035, label=lab)
        bottom += vals
    ax.plot(df["t"], df["score_base"], color="#111", lw=2, label="total score")
    ax.set_ylabel("weighted contribution to the score")
    ax.set_title(f"Why the best window scores what it scores: {w['start_local']} to {w['end_local']} (mean {w['mean_score']:.0f})")
    ax.legend(fontsize=7, ncol=3, loc="upper left")
    ax.grid(alpha=0.25)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d\n%H:%M"))
    fig.tight_layout()
    out = out or (config.RESULTS / "03_best_window_decomposition.png")
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out


def chart_robustness(out=None):
    v = json.loads((config.RESULTS / "validation.json").read_text())
    sens = next(c for c in v["checks"] if c["id"] == "weight_sensitivity")["value"]
    red = next(c for c in v["checks"] if c["id"] == "component_redundancy")["value"]
    matrix = pd.DataFrame(red["matrix"])
    order = ["castability", "sea_state", "clarity", "thermal", "light", "pressure"]
    matrix = matrix.reindex(index=order, columns=order)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), gridspec_kw={"width_ratios": [1, 1.25]})
    ax = axes[0]
    ax.bar(["Spearman rho\n(median)", "Spearman rho\n(worst draw)", "top-1% Jaccard\n(median)", "top-1% Jaccard\n(worst draw)"],
           [sens["spearman_median"], sens["spearman_min"], sens["top1pct_jaccard_median"], sens["top1pct_jaccard_min"]],
           color=["#2c7da0", "#2c7da0", "#7fb069", "#7fb069"])
    ax.set_ylim(0, 1.05)
    ax.set_title("Weight sensitivity: 200 draws at +-25%")
    ax.grid(alpha=0.25, axis="y")
    ax = axes[1]
    im = ax.imshow(matrix.values, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels(order, fontsize=8)
    for i in range(len(order)):
        for j in range(len(order)):
            ax.text(j, i, f"{matrix.values[i, j]:.2f}", ha="center", va="center", fontsize=7,
                    color="white" if abs(matrix.values[i, j]) > 0.6 else "black")
    ax.set_title("Component correlation (Pearson r)")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    out = out or (config.RESULTS / "04_robustness.png")
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out


def make_all() -> list:
    config.RESULTS.mkdir(parents=True, exist_ok=True)
    outs = [chart_climatology(), chart_forecast(), chart_decomposition(), chart_robustness()]
    return [str(o) for o in outs if o]
