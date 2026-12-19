"""Configuration: the spot, the data windows, and every rule/threshold the model uses.

Every threshold carries a `basis` field:
  "cited"      - taken from a published source, with the citation in `source`
  "computed"   - derived by arithmetic from downloaded data or a standard formula
  "heuristic"  - the author's judgement for shore fishing; `source` explains the reasoning
Nothing in this file is presented as measured fact unless basis == "cited" or "computed".
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = ROOT / "data" / "raw"
RESULTS = ROOT / "results"
DB_PATH = ROOT / "db" / "shorecast.sqlite"
QUERIES = ROOT / "queries"

SPOT = {
    "name": "Ahmed's shore spot, Mediterranean beach east of the Damietta mouth",
    "lat": 31.522667,
    "lon": 31.849778,
    "timezone": "Africa/Cairo",
    # from /memory/entities/places/damietta-location-1.md (stated by the user, Nov 24 2026)
}

# Data windows. Weather reanalysis goes back decades; the marine wave archive at this
# location starts later, so the two are collected separately and joined on the overlap.
WEATHER_START = "2015-01-01"
MARINE_START = "2022-01-01"
FORECAST_DAYS = 7

WEATHER_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "cloud_cover",
    "pressure_msl",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
]
MARINE_VARS = [
    "wave_height",
    "wave_period",
    "wave_direction",
    "sea_surface_temperature",
    "ocean_current_velocity",
]
# sea_level_height_msl is requested for the forecast only: it returns null for historical
# dates at this location (checked for 2016, 2018, 2020, 2021, 2022, 2023, 2024).
MARINE_FORECAST_VARS = MARINE_VARS + ["sea_level_height_msl"]

# Component weights for the base ("any shore fish") score. Must sum to 1.0.
WEIGHTS = {
    "castability": 0.20,
    "sea_state": 0.30,
    "clarity": 0.15,
    "thermal": 0.20,
    "light": 0.10,
    "pressure": 0.05,
}

# Per-guild weight overrides. A guild is a group of species that are targeted with
# similar water conditions. Weights are the author's judgement (heuristic).
GUILD_WEIGHTS = {
    "surf":       {"castability": 0.20, "sea_state": 0.35, "clarity": 0.15, "thermal": 0.20, "light": 0.08, "pressure": 0.02},
    "structure":  {"castability": 0.25, "sea_state": 0.20, "clarity": 0.20, "thermal": 0.20, "light": 0.12, "pressure": 0.03},
    "pelagic":    {"castability": 0.15, "sea_state": 0.25, "clarity": 0.10, "thermal": 0.25, "light": 0.22, "pressure": 0.03},
    "estuary":    {"castability": 0.20, "sea_state": 0.25, "clarity": 0.15, "thermal": 0.25, "light": 0.12, "pressure": 0.03},
}

# Ideal significant-wave-height band per guild, metres. Heuristic.
GUILD_WAVE_BAND = {
    "surf": (0.45, 1.20),
    "structure": (0.20, 0.80),
    "pelagic": (0.30, 1.00),
    "estuary": (0.10, 0.70),
}

# Preferred water-clarity band per guild, on the 0-100 clarity index
# (0 = chocolate, 100 = gin clear). Heuristic: the published evidence on turbidity and
# surf-fish assemblages is explicitly inconclusive (Olds et al. 2017).
GUILD_CLARITY_BAND = {
    "surf": (25, 70),
    "structure": (55, 100),
    "pelagic": (45, 95),
    "estuary": (30, 85),
}

# Sea-surface-temperature preference band per guild, degrees C. Heuristic, anchored on the
# site's own 3-year SST distribution and the general observation that eastern-Mediterranean
# coastal fish stay active across a wide range and feed less at the extremes.
GUILD_SST_BAND = {
    "surf": (16.0, 28.0),
    "structure": (17.0, 28.0),
    "pelagic": (18.0, 27.0),
    "estuary": (15.0, 28.0),
}

BANDS = [(80, "excellent"), (65, "good"), (50, "fair"), (35, "poor"), (0, "bad")]

# Hard safety gates. If any fires, the hour is scored 0 and flagged.
# Wind thresholds are anchored on the WMO Beaufort scale (Bft 6 = 39-49 km/h,
# Bft 7 = 50-61 km/h); the wave and rain gates are deliberately conservative heuristics.
GATES = {
    "gust_kmh": {"value": 50.0, "basis": "cited", "source": "WMO Beaufort scale: Bft 7 (near gale) begins at 50 km/h",
                 "label": "gusts at or above near-gale force"},
    "wave_height_m": {"value": 1.6, "basis": "heuristic",
                      "source": "shore-break on an open sand beach; WMO sea state 4 (moderate) starts at 1.25 m and this gate sits above it",
                      "label": "significant wave height at or above 1.6 m"},
    "convective_mm": {"value": 4.0, "basis": "heuristic",
                      "source": "4 mm in an hour with 40 km/h gusts implies an active convective cell; lightning risk on an open beach",
                      "label": "heavy rain with strong gusts"},
    "convective_gust_kmh": {"value": 40.0, "basis": "heuristic",
                            "source": "same as above", "label": "gusts accompanying heavy rain"},
}

# Every scoring rule, with its basis. The report renders this table verbatim.
RULES = [
    {
        "id": "wind_castability",
        "component": "castability",
        "rule": "100 for sustained wind <= 4 m/s, falling linearly to 0 at 12 m/s; multiplied down by up to 25% for a strong cross-shore component",
        "basis": "heuristic",
        "source": "Casting distance and line control degrade with wind; 4 m/s is comfortable, 12 m/s is not fishable with light shore tackle.",
    },
    {
        "id": "wave_band",
        "component": "sea_state",
        "rule": "Full marks inside the guild wave band; the score falls with distance outside it, reaching 0 at 0 m or at 2x the upper bound",
        "basis": "cited",
        "source": "Olds et al. 2017, Fish and Fisheries 18:1-12 (doi:10.1111/faf.12237): surf-fish abundance and size are negatively correlated with wave height, period and speed, while diversity is greatest at intermediate exposure.",
    },
    {
        "id": "wave_period",
        "component": "sea_state",
        "rule": "+5 for a period >= 7 s when Hs >= 0.6 m; -10 for a period < 4 s",
        "basis": "heuristic",
        "source": "A long period means organised swell and more workable water; a sub-4 s period is a short wind sea that drags light tackle.",
    },
    {
        "id": "clarity_index",
        "component": "clarity",
        "rule": "Clarity = 100 * (1 - (0.5*wave_power_norm + 0.3*wind_norm + 0.2*rain48h_norm)); wave power is deep-water flux 0.4906*Hs^2*T kW/m",
        "basis": "computed",
        "source": "Deep-water wave energy flux P = rho*g^2*Hs^2*T/(64*pi) with rho=1025 kg/m3, g=9.81 m/s2, i.e. P[kW/m] = 0.4906*Hs^2*T. Mixing weights are heuristic.",
    },
    {
        "id": "clarity_fit",
        "component": "clarity",
        "rule": "Score peaks inside the guild clarity band and falls linearly outside it",
        "basis": "heuristic",
        "source": "Classic shore-fishing practice: some colour in the water helps in the surf, clear water suits structure fishing. The published evidence is explicitly inconclusive - Olds et al. 2017 report 'no consensus' on turbidity effects in surf zones.",
    },
    {
        "id": "thermal",
        "component": "thermal",
        "rule": "Full marks inside the guild SST band; linear fall to 0 at band_min - 6 C and band_max + 6 C",
        "basis": "heuristic",
        "source": "Eastern-Mediterranean coastal fish are eurythermal; feeding slows at the seasonal extremes. Bands sit inside the site's own measured SST range.",
    },
    {
        "id": "light",
        "component": "light",
        "rule": "100 inside a dawn or dusk window (sunrise -30/+120 min, sunset -120/+30 min), 55 at night, 40 in the middle of the day",
        "basis": "heuristic",
        "source": "Low light concentrates feeding activity for most inshore predators. Olds et al. 2017 note 36 surf-zone studies on temporal variation including time of day, but the direction of the effect is species-specific.",
    },
    {
        "id": "pressure_trend",
        "component": "pressure",
        "rule": "80 when pressure fell >= 1.5 hPa in 3 h, 50 when stable, 40 when it rose >= 1.5 hPa in 3 h",
        "basis": "heuristic",
        "source": "Angling folklore with weak published support. A 13-year angler dataset (PLOS ONE 16(11):e0257882) tested barometric-pressure trend as a candidate predictor of catch; this model keeps the term at 5% weight and reports its contribution so it can be judged on the evidence.",
    },
    {
        "id": "tide",
        "component": "tide",
        "rule": "Not scored in the hindcast (no historical tide data at this location). In the forecast, tide range over the trailing 12 h is reported and scored only if it exceeds 0.15 m",
        "basis": "computed",
        "source": "Open-Meteo marine docs: tides and currents are computed at 0.08 deg (~8 km) resolution and 'accuracy at coastal areas is limited ... not suitable for coastal navigation'.",
    },
]
