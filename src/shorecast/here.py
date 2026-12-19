"""Ask about any point on the map, not just the fixed spot.

    python3 -m shorecast here --lat 31.53 --lon 31.85
    python3 -m shorecast here --lat 31.24 --lon 31.90 --lang ar

What is per-point and what is not:

* Weather, waves, wind, sea temperature and tide come from Open-Meteo for the exact
  coordinates asked for, so any point on earth works.
* The shoreline direction is computed from the OpenStreetMap coastline near the point.
* The score bands are percentiles of *that point's own* last year of hourly scores, so
  "good" means good for this point, not for the reference beach.
* Water depth is still not modelled: there is no bathymetry, so the brief says so.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

import numpy as np

from . import config
from .brief import format_brief
from .derive import build_frame
from .httpcache import fetch_json
from .scoring import clarity_index, components, score_frame, set_band_cuts, weighted_score
from .sources import openmeteo, osm
from .windows import find_windows

USER_AGENT = "shorecast/1.0 (personal shore-fishing conditions model)"
OVERPASS_ENDPOINTS = [
    osm.OVERPASS_URL,
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]


def _overpass(lat: float, lon: float, radius_m: int = 3000, refresh: bool = False) -> dict:
    path = config.DATA_RAW / "adhoc" / f"overpass_{lat:.4f}_{lon:.4f}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    body = urllib.parse.urlencode({"data": osm.overpass_query(lat, lon, radius_m)}).encode()
    payload = None
    last = None
    for endpoint in OVERPASS_ENDPOINTS:
        for attempt in range(2):
            try:
                req = urllib.request.Request(endpoint, data=body, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    payload = json.loads(resp.read())
                break
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
                last = exc
                time.sleep(3 * (attempt + 1))
        if payload is not None:
            break
    if payload is None:
        raise RuntimeError(f"Overpass is not answering right now ({last}). "
                           "Try again in a minute, or pass a point where the coastline is already cached.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return payload


def here(lat: float, lon: float, lang: str = "en", days: int = 7,
         history_days: int = 365, tz: str | None = None, refresh: bool = False,
         name: str | None = None, log=print) -> list[str]:
    tz = tz or config.SPOT["timezone"]
    tag = f"{lat:.4f}_{lon:.4f}"
    group = "adhoc"

    log(f"fetching forecast for {lat:.4f}, {lon:.4f} ...")
    w_fc = fetch_json(openmeteo.forecast_weather_url(lat, lon, days), group, f"fc_weather_{tag}.json")
    m_fc = fetch_json(openmeteo.forecast_marine_url(lat, lon, days), group, f"fc_marine_{tag}.json")

    end = (date.today() - timedelta(days=6)).isoformat()
    start = (date.today() - timedelta(days=history_days)).isoformat()
    log(f"fetching {history_days} days of history to fit this point's own scale ...")
    w_h = fetch_json(openmeteo.archive_weather_url(lat, lon, start, end), group, f"hist_weather_{tag}.json")
    m_h = fetch_json(openmeteo.archive_marine_url(lat, lon, start, end), group, f"hist_marine_{tag}.json")

    log("computing the shoreline direction from OpenStreetMap ...")
    over = _overpass(lat, lon, refresh=refresh)
    sea_ref = (m_fc.get("latitude"), m_fc.get("longitude"))
    fallback_note = None
    try:
        shore = osm.shore_orientation(over, lat, lon, sea_reference=sea_ref)
        seaward = shore["seaward_bearing_deg"]
    except ValueError:
        # No mapped coastline within 3 km (common inland, on a river, or on a coast OSM has
        # not traced). Fall back to the bearing from the point to the nearest sea grid cell,
        # and say so instead of pretending the shoreline was measured.
        if not sea_ref or sea_ref[0] is None:
            raise
        seaward = osm.bearing_deg(lon, lat, sea_ref[1], sea_ref[0])
        shore = {"seaward_bearing_deg": seaward, "shoreline_bearing_deg": (seaward + 90) % 360}
        fallback_note = ("No mapped coastline within 3 km of this point, so the seaward "
                         "direction is the bearing to the nearest sea grid cell, not a traced shore.")

    hist = build_frame(w_h, m_h, tz, seaward)
    fc = build_frame(w_fc, m_fc, tz, seaward)
    if fc.empty:
        return ["No forecast hours returned for this point."]

    comp = components(hist, "surf")
    base_hist = weighted_score(comp, config.WEIGHTS)
    pct = np.nanpercentile(base_hist.to_numpy(dtype=float), [90, 70, 40, 15])
    cuts = [(float(pct[0]), "excellent"), (float(pct[1]), "good"),
            (float(pct[2]), "fair"), (float(pct[3]), "poor")]
    set_band_cuts(cuts)

    sc = score_frame(fc, "base")
    fc["score_base"] = sc["score"]
    fc["band_base"] = sc["band"]
    fc["unsafe"] = sc["unsafe"]
    fc["gate_reason"] = sc["gate_reason"]
    fc["clarity_index"] = clarity_index(fc)

    windows = find_windows(fc.assign(score=fc["score_base"]), threshold=cuts[1][0])
    if windows.empty:
        # nothing reaches this point's own "good" band: fall back to its "fair" band so the
        # answer still names a time instead of saying nothing
        windows = find_windows(fc.assign(score=fc["score_base"]), threshold=cuts[2][0])
    rows = fc.reset_index().to_dict("records")
    wins = windows.to_dict("records") if not windows.empty else []

    label = name or f"point {lat:.4f}, {lon:.4f}"
    lines = format_brief(rows, wins, label, lat, lon, tz,
                         lang=lang, cuts=cuts)
    lines.append("")
    lines.append(f"Shoreline: seaward bearing {seaward:.0f} deg "
                 f"({shore.get('shoreline_bearing_deg', float('nan')):.0f} deg along the shore).")
    if fallback_note:
        lines.append(fallback_note)
    lines.append(f"Scale: percentiles of this point's own last {history_days} days "
                 f"(excellent >= {cuts[0][0]:.0f}, good >= {cuts[1][0]:.0f}).")
    return lines
