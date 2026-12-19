"""What each source is, in the terms the report has to use.

kind: "model" = numerical model output; "reanalysis" = model assimilating observations;
"observed" = direct measurement; "curated" = a database compiled from literature.
None of the sources here is a local instrument at the spot.
"""
from __future__ import annotations

SOURCES = {
    "openmeteo_archive_weather": {
        "name": "Open-Meteo Historical Weather API (ERA5 reanalysis)",
        "url": "https://open-meteo.com/en/docs/historical-weather-api",
        "kind": "reanalysis",
        "resolution": "0.25 deg (~28 km) grid",
        "covers": "1940 to ~5 days before today",
        "update": "ERA5 is published with a delay of about 5 days; the API is refreshed continuously",
        "used_for": "wind speed/direction/gusts, pressure, rain, cloud, air temperature, sunrise/sunset",
        "caveat": "A 0.25 deg cell cannot resolve a sea breeze at a beach. Wind here is a regional value, not what a rod feels on the sand.",
    },
    "openmeteo_archive_marine": {
        "name": "Open-Meteo Marine API, historical mode (wave model)",
        "url": "https://open-meteo.com/en/docs/marine-weather-api",
        "kind": "model",
        "resolution": "response grid cell 31.5417N 31.8750E; the API's wave models are 5-9 km",
        "covers": "wave height at this cell from 2021-10; sea-surface temperature from 2023-01",
        "update": "continuously",
        "used_for": "significant wave height, wave period and direction, sea-surface temperature, surface current",
        "caveat": "Wave height is the model's significant wave height at the cell, not the breaker height on this beach. Breaking height needs the local bathymetry, which this project does not have.",
    },
    "openmeteo_forecast_weather": {
        "name": "Open-Meteo Forecast API",
        "url": "https://open-meteo.com/en/docs",
        "kind": "model",
        "resolution": "seamless best-match blend of high-resolution models",
        "covers": "7 days ahead",
        "update": "several times a day",
        "used_for": "the forecast window: wind, gusts, pressure, rain, sunrise/sunset",
        "caveat": "Forecast skill falls with lead time; a day-7 window is an outlook, not a promise.",
    },
    "openmeteo_forecast_marine": {
        "name": "Open-Meteo Marine API, forecast mode",
        "url": "https://open-meteo.com/en/docs/marine-weather-api",
        "kind": "model",
        "resolution": "response grid cell 31.5417N 31.8750E",
        "covers": "7 days ahead, including sea level (tide)",
        "update": "several times a day",
        "used_for": "wave height/period/direction, sea-surface temperature, sea level",
        "caveat": "The API's own note: tides and currents are computed at 0.08 deg (~8 km) and 'accuracy at coastal areas is limited ... not suitable for coastal navigation'.",
    },
    "osm_overpass": {
        "name": "OpenStreetMap coastline via the Overpass API",
        "url": "https://overpass-api.de/api/interpreter",
        "kind": "curated",
        "resolution": "vector coastline, ODbL",
        "covers": "current OSM data",
        "update": "continuously",
        "used_for": "shoreline bearing and seaward direction, beach and breakwater presence",
        "caveat": "OSM is crowd-sourced. The coastline here is accurate to a few metres, which is enough for a wind sector and not enough for a casting distance.",
    },
    "fishbase": {
        "name": "FishBase species pages and country lists",
        "url": "https://www.fishbase.se/",
        "kind": "curated",
        "resolution": "species level",
        "covers": "compiled literature",
        "update": "periodic",
        "used_for": "depth range, temperature range, distribution, spawning season, Egypt presence",
        "caveat": "Depth ranges describe the species across its whole range, not this beach. Country lists are known to be incomplete for some species.",
    },
    "egypt_mediterranean_survey": {
        "name": "Mehanna & Farouk 2021, Length-weight relationships of 60 fish species from the eastern Mediterranean, Egypt (GFCM-GSA 26)",
        "url": "https://www.frontiersin.org/journals/marine-science/articles/10.3389/fmars.2021.625422/full",
        "kind": "curated",
        "resolution": "species level, Egyptian Mediterranean (GSA 26)",
        "covers": "survey data",
        "update": "static publication",
        "used_for": "a second, Egypt-specific presence check for species FishBase's country list omits",
        "caveat": "Trawl and survey catch, not shore catch.",
    },
    "surf_zone_review": {
        "name": "Olds et al. 2017, The ecology of fish in the surf zones of ocean beaches: a global review, Fish and Fisheries 18:1-12",
        "url": "https://doi.org/10.1111/faf.12237",
        "kind": "curated",
        "resolution": "review of 152 studies",
        "covers": "global surf-zone literature",
        "update": "static publication",
        "used_for": "the direction of the wave-height and exposure effect on surf-fish abundance and diversity",
        "caveat": "Global and mostly temperate; none of the reviewed studies is on this coast.",
    },
}
