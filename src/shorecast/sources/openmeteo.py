"""Open-Meteo endpoints: ERA5 weather archive, marine wave archive, and the live forecast.

All requests ask for UTC timestamps (timezone=UTC) so the frame has no ambiguous or
repeated hours across DST changes; local time is applied once, in derive.py.
"""
from __future__ import annotations

from urllib.parse import urlencode

from ..config import (FORECAST_DAYS, MARINE_FORECAST_VARS, MARINE_VARS,
                      WEATHER_VARS)

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def _q(params: dict) -> str:
    return urlencode({k: v for k, v in params.items() if v is not None})


def archive_weather_url(lat: float, lon: float, start: str, end: str) -> str:
    return ARCHIVE_URL + "?" + _q({
        "latitude": lat, "longitude": lon,
        "start_date": start, "end_date": end,
        "hourly": ",".join(WEATHER_VARS),
        "daily": "sunrise,sunset",
        "models": "era5",
        "timezone": "UTC",
    })


def archive_marine_url(lat: float, lon: float, start: str, end: str) -> str:
    return MARINE_URL + "?" + _q({
        "latitude": lat, "longitude": lon,
        "start_date": start, "end_date": end,
        "hourly": ",".join(MARINE_VARS),
        "timezone": "UTC",
    })


def forecast_weather_url(lat: float, lon: float, days: int = FORECAST_DAYS) -> str:
    return FORECAST_URL + "?" + _q({
        "latitude": lat, "longitude": lon,
        "hourly": ",".join(WEATHER_VARS),
        "daily": "sunrise,sunset",
        "forecast_days": days,
        "timezone": "UTC",
    })


def forecast_marine_url(lat: float, lon: float, days: int = FORECAST_DAYS) -> str:
    return MARINE_URL + "?" + _q({
        "latitude": lat, "longitude": lon,
        "hourly": ",".join(MARINE_FORECAST_VARS),
        "forecast_days": days,
        "timezone": "UTC",
    })
