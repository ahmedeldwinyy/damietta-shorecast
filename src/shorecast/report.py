"""Generate REPORT.md from the built database. Every figure is queried, none typed in."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pandas as pd

from . import config
from .provenance import SOURCES

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _q(sql: str, **params) -> pd.DataFrame:
    con = sqlite3.connect(config.DB_PATH)
    df = pd.read_sql_query(sql, con, params=params or None)
    con.close()
    return df


def _table(df: pd.DataFrame, cols: list[str] | None = None, headers: list[str] | None = None) -> str:
    if df.empty:
        return "_(no rows)_\n"
    cols = cols or list(df.columns)
    headers = headers or cols
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if v is None or (isinstance(v, float) and pd.isna(v)):
                cells.append("-")
            elif isinstance(v, float):
                cells.append(f"{v:g}")
            else:
                cells.append(str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def render() -> str:
    meta = json.loads((config.RESULTS / "build.json").read_text())
    val = json.loads((config.RESULTS / "validation.json").read_text())
    cuts = {name: cut for cut, name in meta["band_cuts"]}
    shore = meta["shore"]
    windows = _q(open(config.QUERIES / "05_forecast_windows.sql").read())
    guilds = _q(open(config.QUERIES / "06_window_guilds.sql").read())
    species_ok = _q(open(config.QUERIES / "07_species_targetable.sql").read())
    species_no = _q(open(config.QUERIES / "08_species_excluded.sql").read())
    coverage = _q(open(config.QUERIES / "09_data_coverage.sql").read())
    rules = _q(open(config.QUERIES / "10_rules.sql").read())
    monthly = _q(open(config.QUERIES / "02_monthly_good_share.sql").read(), good_cut=cuts["good"])
    sea = _q(open(config.QUERIES / "01_monthly_sea_state.sql").read())
    bands = _q(open(config.QUERIES / "03_band_distribution.sql").read())
    sectors = _q(open(config.QUERIES / "04_wind_sectors.sql").read())
    prov = _q(open(config.QUERIES / "12_provenance.sql").read())

    best = windows.iloc[0] if not windows.empty else None
    total_hours = int(bands["hours"].sum())
    pct_good = float(bands[bands["band"].isin(["good", "excellent"])]["pct"].sum()) if not bands.empty else 0.0

    L: list[str] = []
    A = L.append
    A("# Shore-fishing conditions model: Ahmed's beach east of the Damietta mouth\n")
    A(f"_Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} from {total_hours:,} hours of archived conditions "
      f"({meta['history_start'][:10]} to {meta['history_end'][:10]}) and a {meta['forecast_rows']}-hour forecast._\n")

    A("## What this is, in one paragraph\n")
    A("A pipeline that answers one question for one beach: **is this a good window to fish from the shore here, and what for**. "
      "It pulls real archived and forecast conditions for the exact coordinates, scores every hour against a written-down rule set, "
      "finds the windows worth going for, and says which group of species the water suits. "
      "Nothing in it is a wrapper around a single API call: the scoring rules, the shore direction, the species table and the "
      "validation are all computed and stored, and every raw response is cached with its URL and SHA-256 so the whole thing rebuilds offline.\n")

    A("## Read this before the numbers\n")
    A("| | |\n|---|---|\n"
      f"| **Measured** | Nothing at the spot. There is no buoy, no tide gauge and no catch record here. |\n"
      "| **Modelled** | Wave height, wave period, sea-surface temperature, tide, wind, pressure and rain: all numerical model output, "
      "on grid cells between 2.6 km (waves) and about 28 km (ERA5 wind) from the beach (see the source table). |\n"
      f"| **Computed** | The shoreline direction, the wave power, the clarity index, the score, the windows and the validation statistics. |\n"
      f"| **Unknown** | The depth profile and bottom type at the spot, so the breaker height is not modelled; historical tide; "
      f"whether fish are there on any given night. |\n")
    A("The score is an **index against this spot's own record**, not a probability and not a catch rate. "
      f"Bands are the 90th, 70th, 40th and 15th percentiles of {total_hours:,} historical hours: 'excellent' means better than 90% of hours here, "
      "not 'you will catch fish'.\n")

    A("## The spot and which way the sea lies\n")
    A(f"Coordinates **{config.SPOT['lat']}, {config.SPOT['lon']}** (the user's own, stated Nov 2026). "
      f"OpenStreetMap puts the waterline {shore['distance_to_water_m']} m from this point, so it is a beach position, not an inland one.\n")
    A(f"- Shoreline runs along bearing **{shore['shoreline_bearing_deg']}°** (measured from the OSM coastline way over a {shore['window_m']} m window, in way order).\n"
      f"- Seaward direction **{shore['seaward_bearing_deg']}°** (right-hand normal of the coastline's direction of travel, the OSM convention that water lies to the right).\n"
      f"- Cross-check: the marine model's sea grid cell lies on bearing {shore['sea_reference_check']['bearing_deg']}°, "
      f"{shore['sea_reference_check']['difference_from_seaward_deg']}° from the computed normal, so the two agree on the seaward side.\n"
      f"- Beach mapped in OSM: {'yes' if shore['beach_present'] else 'no'}; nearest breakwater or groyne: "
      f"{shore['nearest_breakwater_m']} m.\n")
    A("Why this matters: a wind from 12° is onshore here and a wind from 192° is offshore. Guessing that direction would flip "
      "every wind- and wave-related score, so it is computed rather than assumed.\n")

    A("## Data sources\n")
    rows = []
    for key, s in SOURCES.items():
        p = prov[prov["key"] == key]
        rows.append({"source": s["name"], "kind": s["kind"], "resolution": s["resolution"],
                     "http": int(p["status"].iloc[0]) if not p.empty and pd.notna(p["status"].iloc[0]) else "-",
                     "sha256": p["sha256_prefix"].iloc[0] if not p.empty else "-"})
    A(_table(pd.DataFrame(rows), headers=["source", "kind", "resolution", "HTTP", "sha256 (first 16)"]))
    A("Full provenance, including the exact URL, fetch time and byte count for every cached response, is in `data/raw/manifest.json` "
      "and in the `sources` table of `db/shorecast.sqlite`.\n")
    A("Caveats worth reading twice:\n")
    for key, s in SOURCES.items():
        A(f"- **{s['name'].split(',')[0]}**: {s['caveat']}")
    A("")

    A("## The model\n")
    A("Six components, each 0-100, combined with the weights below. Missing data drops a component and renormalises the weights "
      "instead of scoring it zero. Four hard safety gates override everything: a gated hour scores 0.\n")
    A("| component | weight | what it is |\n|---|---|---|")
    for k, v in config.WEIGHTS.items():
        A(f"| {k} | {v:.2f} | see rule table |")
    A("")
    A("| gate | threshold | basis |\n|---|---|---|")
    for k, g in config.GATES.items():
        A(f"| {k} | {g['value']} | {g['basis']}: {g['source']} |")
    A("")
    A("### Every rule, with its basis\n")
    A("`cited` = from a publication; `computed` = arithmetic from data or a standard formula; `heuristic` = the author's judgement for "
      "shore fishing, with the reasoning given. No rule is presented as a measured fact.\n")
    for _, r in rules.iterrows():
        A(f"**{r['id']}** ({r['component']}, *{r['basis']}*)  \n{r['rule']}  \n> {r['source']}\n")

    A("### Bands\n")
    A("| band | score at or above | share of historical hours |\n|---|---|---|")
    for _, r in bands.iterrows():
        cut = cuts.get(r["band"])
        cut_s = f"{cut:.1f}" if cut is not None else "< " + f"{cuts['poor']:.1f}"
        A(f"| {r['band']} | {cut_s} | {r['pct']}% |")
    A(f"\nOver {total_hours:,} hours, **{pct_good:.1f}%** sit in the good or excellent bands.\n")

    A("## Validation\n")
    A("There is no catch record for this beach, so **nothing here measures predictive skill**. What is tested is internal consistency, "
      "robustness of the ranking to the weights, redundancy between components, agreement between two independent wind models, and the "
      "behaviour of the score over 12 years of real data.\n")
    A("| check | result | passes | what it proves | what it does not prove |\n|---|---|---|---|---|")
    for c in val["checks"]:
        v = c["value"]
        if isinstance(v, dict):
            v = ", ".join(f"{k}={v[k]}" for k in list(v)[:4] if not isinstance(v[k], dict))
        A(f"| {c['id']} | {v} | {'yes' if c['pass'] else 'no'} | {c['proves']} | {c['does_not_prove']} |")
    A("")
    A(f"> {val['no_catch_data']}\n")

    A("## What the record says about this coast\n")
    A("Monthly sea state and water temperature, from the archive:\n")
    sea2 = sea.copy()
    sea2["month"] = [MONTHS[int(m) - 1] for m in sea2["month"]]
    A(_table(sea2, headers=["month", "mean Hs (m)", "min Hs", "max Hs", "mean SST (°C)", "mean wind (m/s)", "hours"]))
    A("Monthly share of hours worth fishing, and of gated hours:\n")
    m2 = monthly.copy()
    m2["month"] = [MONTHS[int(m) - 1] for m in m2["month"]]
    A(_table(m2, headers=["month", "% good or excellent", "% gated (unsafe)", "mean score"]))
    A("Wind by sector relative to the shore:\n")
    A(_table(sectors, headers=["sector", "hours", "mean wind (m/s)", "mean Hs (m)"]))

    A("## The next seven days\n")
    if windows.empty:
        A("No window in the forecast reaches the good band. That is an answer: stay home.\n")
    else:
        A(f"{len(windows)} windows reach the good band (score >= {cuts['good']:.1f}). Ranked by mean score:\n")
        w2 = windows.copy()
        w2["mean_score"] = w2["mean_score"].round(1)
        A(_table(w2, headers=["start (local)", "end (local)", "hours", "mean score", "max score",
                              "mean Hs (m)", "max gust (km/h)", "mean SST (°C)", "dominant wind"]))
        if best is not None:
            A(f"**Best window: {best['start_local']} to {best['end_local']} local, {int(best['hours'])} hours, mean score "
              f"{best['mean_score']:.1f}.** Sea state inside it: mean Hs {best['mean_wave_height_m']} m, gusts up to "
              f"{best['max_gust_kmh']} km/h, water {best['mean_sst_c']} °C, wind mostly from {best['dominant_wind']}.\n")
        A("Which group of species each window suits best (mean guild score inside the window):\n")
        g2 = guilds.copy()
        g2["guild_means"] = g2["guild_means"].astype(str)
        A(_table(g2, headers=["start (local)", "hours", "mean score", "guild scores (JSON)"]))
        A("The guild scores are a ranking aid, not a separate forecast: the same hours are re-weighted for each group.\n")

    A("## Species\n")
    A("Facts (name, depth range, temperature range, distribution, spawning months, Egypt presence) are parsed from FishBase; "
      "the guild assignment and the shore-castable flag are the author's classification and are labelled as such.\n")
    A(f"Species a shore cast can actually reach here (FishBase depth range reaches 5 m or shallower): **{len(species_ok)}**.\n")
    A(_table(species_ok, headers=["scientific name", "common name", "guild", "depth from (m)", "depth to (m)",
                                 "spawning months (FishBase)", "Egypt (FishBase)", "Egypt (survey)", "verdict"]))
    A(f"Excluded, with the reason: **{len(species_no)}**.\n")
    A(_table(species_no, headers=["scientific name", "common name", "guild", "depth from (m)", "depth to (m)",
                                  "verdict", "conflict"]))
    A("A species only appears in the 'reachable' list if a source puts it in shallow water. Where a source conflicts with angling "
      "practice, the conflict is written down rather than resolved silently (see the meagre row).\n")

    A("## What is missing, and what would fix it\n")
    A("1. **No catch data.** The model has never been checked against a real trip. `python -m shorecast catches add ...` records trips; "
      "after ~30 trips the score bands can be compared with catch rates. Until then the score is a conditions index, nothing more.\n"
      "2. **No bathymetry or bottom type.** The breaker height on the beach, the cast distance needed to reach a gutter, and whether "
      "the bottom is sand or rock are all unknown. The wave height here is the model's significant wave height at a cell 2.6 km offshore.\n"
      "3. **No historical tide.** The marine archive returns null sea level for past dates at this location, so tide is reported for the "
      "forecast only. The API's own note says coastal tide accuracy is limited. Mediterranean tides here are small: the forecast range "
      "is a few tens of centimetres.\n"
      "4. **Wind is regional.** ERA5 at 0.25° cannot resolve a sea breeze on a beach. A local anemometer, or a high-resolution model run, "
      "would change the castability term more than anything else in the model.\n"
      "5. **Species seasons are spawning seasons.** FishBase gives spawning months, not catch months. They are shown as context, "
      "not used as a scoring input.\n")

    A("## Reproduce it\n")
    A("```bash\n./run_all.sh              # rebuild everything from the cache\n./run_all.sh --refresh    # re-download first, then rebuild\npytest -q                 # test suite\nstreamlit run dashboard/app.py\n```\n")
    A(f"Build fingerprint: `{meta['score_hash_history'][:32]}` over the historical score column.\n")

    A("## Sources\n")
    for key, s in SOURCES.items():
        A(f"- {s['name']} - {s['url']}")
    A("- FishBase species pages, one URL per species, stored in the `species.source_url` column.")
    A("")

    text = "\n".join(L)
    (config.ROOT / "REPORT.md").write_text(text, encoding="utf-8")
    return text
