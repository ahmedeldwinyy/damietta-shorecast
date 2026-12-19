"""Build the dataset: join the cached responses, derive features, score every hour, write SQLite."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import config
from .derive import build_frame, data_quality
from .httpcache import DATA_RAW, load_manifest
from .scoring import COMPONENTS, score_frame
from .sources import fishbase, osm
from .species import SPECIES, build_species
from .windows import find_windows

HISTORY_FILES = sorted((DATA_RAW / "openmeteo" / "weather_archive").glob("*.json"))
MARINE_FILES = sorted((DATA_RAW / "openmeteo" / "marine_archive").glob("*.json"))
FORECAST_W = DATA_RAW / "openmeteo" / "forecast" / "weather_forecast.json"
FORECAST_M = DATA_RAW / "openmeteo" / "forecast" / "marine_forecast.json"


def _merge(paths, daily: bool) -> dict:
    frames, dailies = [], []
    for p in paths:
        payload = json.loads(p.read_text())
        h = payload["hourly"]
        df = pd.DataFrame({k: v for k, v in h.items() if k != "time"})
        df.index = pd.to_datetime(h["time"], utc=True)
        frames.append(df)
        if daily and payload.get("daily"):
            d = pd.DataFrame(payload["daily"])
            dailies.append(d)
    df = pd.concat(frames).sort_index()
    df = df[~df.index.duplicated(keep="first")]
    out = {"hourly": {"time": [t.isoformat() for t in df.index]}}
    for c in df.columns:
        out["hourly"][c] = df[c].tolist()
    if daily and dailies:
        dd = pd.concat(dailies).drop_duplicates(subset=["time"]).sort_values("time")
        out["daily"] = {c: dd[c].tolist() for c in dd.columns}
    return out


def load_inputs() -> dict:
    if not HISTORY_FILES:
        raise RuntimeError("no cached weather archive; run `collect` first")
    weather_hist = _merge(HISTORY_FILES, daily=True)
    marine_hist = _merge(MARINE_FILES, daily=False) if MARINE_FILES else None
    weather_fc = json.loads(FORECAST_W.read_text())
    marine_fc = json.loads(FORECAST_M.read_text())
    overpass = json.loads((DATA_RAW / "osm" / "coastline.json").read_text())
    return {"weather_hist": weather_hist, "marine_hist": marine_hist,
            "weather_fc": weather_fc, "marine_fc": marine_fc, "overpass": overpass}


def load_species() -> list:
    facts, egypt = {}, {}
    for slug, *_ in SPECIES:
        sp = DATA_RAW / "fishbase" / "summary" / f"{slug}.html"
        cp = DATA_RAW / "fishbase" / "country" / f"{slug}.html"
        facts[slug] = fishbase.parse_species(slug, sp.read_text(encoding="utf-8", errors="replace"))
        egypt[slug] = fishbase.parse_country_list(cp.read_text(encoding="utf-8", errors="replace")) if cp.exists() else None
    return build_species(facts, egypt, {})


def survey_presence() -> str | None:
    p = DATA_RAW / "literature" / "frontiers_2021_gsa26.html"
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else None


def build(offline: bool = False, log=print) -> dict:
    inputs = load_inputs()
    sea_cell = inputs["marine_fc"].get("latitude"), inputs["marine_fc"].get("longitude")
    shore = osm.shore_orientation(inputs["overpass"], config.SPOT["lat"], config.SPOT["lon"],
                                  sea_reference=sea_cell)
    seaward = shore["seaward_bearing_deg"]

    hist = build_frame(inputs["weather_hist"], inputs["marine_hist"], config.SPOT["timezone"], seaward)
    fc = build_frame(inputs["weather_fc"], inputs["marine_fc"], config.SPOT["timezone"], seaward)

    guilds = ["base", "surf", "structure", "pelagic", "estuary"]

    # Band cut points are percentiles of this spot's own record, fitted on the historical
    # hourly base score. They are stored in meta and printed in the report.
    from .scoring import set_band_cuts
    pct = np.nanpercentile(hist_scores_preview(hist), [90, 70, 40, 15])
    cuts = [(float(pct[0]), "excellent"), (float(pct[1]), "good"), (float(pct[2]), "fair"), (float(pct[3]), "poor")]
    set_band_cuts(cuts)
    for name, frame in (("history", hist), ("forecast", fc)):
        for g in guilds:
            sc = score_frame(frame, g)
            frame[f"score_{g}"] = sc["score"]
            frame[f"band_{g}"] = sc["band"]
            if g == "base":
                frame["unsafe"] = sc["unsafe"]
                frame["gate_reason"] = sc["gate_reason"]
                for c in COMPONENTS:
                    frame[f"c_{c}"] = sc[c]
                    frame[f"w_{c}"] = sc[f"contrib_{c}"]
    hist["series"] = "history"
    fc["series"] = "forecast"

    species = load_species()
    survey = survey_presence()

    windows = find_windows(fc.assign(unsafe=fc["unsafe"], score=fc["score_base"],
                                     wave_height=fc["wave_height"],
                                     wind_gusts_10m=fc["wind_gusts_10m"],
                                     sea_surface_temperature=fc["sea_surface_temperature"]),
                           threshold=float(pct[1]))
    per_guild_windows = {}
    if not windows.empty:
        # for each window, the guild that the window suits best (mean guild score inside it)
        guild_means = []
        for _, w in windows.iterrows():
            seg = fc.loc[(fc.index >= w["start_utc"]) & (fc.index < w["end_utc"])]
            gm = {g: round(float(seg[f"score_{g}"].mean()), 1) for g in guilds if g != "base"}
            guild_means.append(gm)
        windows["guild_means"] = [json.dumps(g, sort_keys=True) for g in guild_means]
        windows["best_guild"] = [max(g, key=g.get) for g in guild_means]

    _write_db(hist, fc, species, survey, shore, windows, per_guild_windows)
    config.RESULTS.mkdir(parents=True, exist_ok=True)
    meta = {
        "spot": config.SPOT,
        "shore": shore,
        "history_rows": int(len(hist)),
        "forecast_rows": int(len(fc)),
        "history_start": str(hist["local_time"].iloc[0]),
        "history_end": str(hist["local_time"].iloc[-1]),
        "forecast_start": str(fc["local_time"].iloc[0]),
        "forecast_end": str(fc["local_time"].iloc[-1]),
        "data_quality_history": data_quality(hist),
        "data_quality_forecast": data_quality(fc),
        "score_hash_history": hashlib.sha256(np.round(hist["score_base"].fillna(-1).to_numpy(), 6).tobytes()).hexdigest(),
        "score_hash_forecast": hashlib.sha256(np.round(fc["score_base"].fillna(-1).to_numpy(), 6).tobytes()).hexdigest(),
        "windows_forecast": int(len(windows)),
        "band_cuts": cuts,
        "band_cut_basis": "percentiles 90/70/40/15 of the historical hourly base score at this spot",
    }
    (config.RESULTS / "build.json").write_text(json.dumps(meta, indent=1, default=str))
    log(f"built {len(hist)} history hours, {len(fc)} forecast hours, {len(windows)} forecast windows")
    return meta


def hist_scores_preview(hist) -> np.ndarray:
    """Base score over the historical frame, computed before band cuts exist."""
    from .scoring import score_frame
    return score_frame(hist, "base")["score"].to_numpy()


def _write_db(hist, fc, species, survey, shore, windows, per_guild_windows) -> None:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if config.DB_PATH.exists():
        config.DB_PATH.unlink()
    con = sqlite3.connect(config.DB_PATH)
    cur = con.cursor()
    cur.executescript("""
    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE sources(key TEXT PRIMARY KEY, name TEXT, url TEXT, kind TEXT, resolution TEXT,
                         covers TEXT, update_cadence TEXT, used_for TEXT, caveat TEXT,
                         status INTEGER, fetched_at TEXT, sha256 TEXT, bytes INTEGER);
    CREATE TABLE rules(id TEXT PRIMARY KEY, component TEXT, rule TEXT, basis TEXT, source TEXT);
    CREATE TABLE species(slug TEXT PRIMARY KEY, scientific_name TEXT, common_name_en TEXT, guild TEXT,
                         depth_min_m REAL, depth_max_m REAL, temp_min_c REAL, temp_max_c REAL,
                         spawning_months TEXT, egypt_fishbase INTEGER, egypt_survey INTEGER,
                         shore_reachable INTEGER, shore_verdict TEXT, conflict TEXT, note TEXT, source_url TEXT);
    CREATE TABLE hourly(series TEXT, utc_time TEXT, local_time TEXT, local_date TEXT, local_hour INTEGER,
                        month INTEGER, year INTEGER, wind_speed_ms REAL, wind_direction_10m REAL,
                        wind_gusts_10m REAL, wind_onshore REAL, wind_shore_angle_deg REAL,
                        wave_height REAL, wave_period REAL, wave_direction REAL, wave_power_kw_m REAL,
                        sea_surface_temperature REAL, precipitation REAL, rain_24h_mm REAL, rain_48h_mm REAL,
                        pressure_msl REAL, pressure_trend_3h_hpa REAL, cloud_cover REAL,
                        tide_range_12h_m REAL, clarity_index REAL,
                        score_base REAL, score_surf REAL, score_structure REAL, score_pelagic REAL,
                        score_estuary REAL, band_base TEXT, unsafe INTEGER, gate_reason TEXT,
                        c_castability REAL, c_sea_state REAL, c_clarity REAL, c_thermal REAL,
                        c_light REAL, c_pressure REAL, w_castability REAL, w_sea_state REAL,
                        w_clarity REAL, w_thermal REAL, w_light REAL, w_pressure REAL);
    CREATE TABLE windows(guild TEXT, start_utc TEXT, end_utc TEXT, start_local TEXT, end_local TEXT,
                         hours INTEGER, mean_score REAL, max_score REAL, min_score REAL,
                         mean_wave_height_m REAL, max_gust_kmh REAL, mean_sst_c REAL, dominant_wind TEXT,
                         guild_means TEXT);
    """)
    from .scoring import clarity_index
    from .provenance import SOURCES
    manifest = load_manifest()["entries"]

    prefixes = {
        "openmeteo_archive_weather": "openmeteo/weather_archive",
        "openmeteo_archive_marine": "openmeteo/marine_archive",
        "openmeteo_forecast_weather": "openmeteo/forecast/weather_forecast",
        "openmeteo_forecast_marine": "openmeteo/forecast/marine_forecast",
        "osm_overpass": "osm/coastline",
        "fishbase": "fishbase/summary",
        "egypt_mediterranean_survey": "literature/frontiers",
    }
    for key, meta in SOURCES.items():
        prefix = prefixes.get(key)
        entry = next((v for k, v in sorted(manifest.items()) if prefix and k.startswith(prefix)), None)
        cur.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (key, meta["name"], meta["url"], meta["kind"], meta["resolution"], meta["covers"],
                     meta["update"], meta["used_for"], meta["caveat"],
                     entry["status"] if entry else None, entry["fetched_at"] if entry else None,
                     entry["sha256"] if entry else None, entry["bytes"] if entry else None))

    for r in config.RULES:
        cur.execute("INSERT INTO rules VALUES (?,?,?,?,?)",
                    (r["id"], r["component"], r["rule"], r["basis"], r["source"]))

    for s in species:
        row = s.as_row()
        survey_hit = bool(survey and _name_in(s.scientific_name, survey))
        cur.execute("INSERT INTO species VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            row["slug"], row["scientific_name"], s.facts.get("common_name_en"), row["guild"],
            row["depth_min_m"], row["depth_max_m"], row["temp_min_c"], row["temp_max_c"],
            row["spawning_months"], int(row["egypt_present"]), int(survey_hit),
            int(row["shore_reachable"]), row["shore_verdict"], row["conflict"], row["note"], row["source_url"]))

    cols = ["series", "utc_time", "local_time", "local_date", "local_hour", "month", "year",
            "wind_speed_ms", "wind_direction_10m", "wind_gusts_10m", "wind_onshore",
            "wind_shore_angle_deg", "wave_height", "wave_period", "wave_direction",
            "wave_power_kw_m", "sea_surface_temperature", "precipitation", "rain_24h_mm",
            "rain_48h_mm", "pressure_msl", "pressure_trend_3h_hpa", "cloud_cover",
            "tide_range_12h_m"]
    for frame in (hist, fc):
        out = frame.copy()
        out["utc_time"] = out.index.strftime("%Y-%m-%dT%H:%M:%SZ")
        out["clarity_index"] = clarity_index(frame)
        out["unsafe"] = out["unsafe"].astype(int)
        keep = cols + ["clarity_index", "score_base", "score_surf", "score_structure",
                       "score_pelagic", "score_estuary", "band_base", "unsafe", "gate_reason",
                       "c_castability", "c_sea_state", "c_clarity", "c_thermal", "c_light", "c_pressure",
                       "w_castability", "w_sea_state", "w_clarity", "w_thermal", "w_light", "w_pressure"]
        sub = out.reindex(columns=keep)
        sub.to_sql("hourly", con, if_exists="append", index=False)

    for _, r in windows.iterrows():
        cur.execute("INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            "base", str(r["start_utc"]), str(r["end_utc"]), r["start_local"], r["end_local"],
            int(r["hours"]), r["mean_score"], r["max_score"], r["min_score"],
            r["mean_wave_height_m"], r["max_gust_kmh"], r["mean_sst_c"], r["dominant_wind"],
            r.get("guild_means")))
    con.commit()
    con.close()


def _name_in(name: str, html: str) -> bool:
    import re
    return re.search(re.escape(name), html, re.I) is not None
