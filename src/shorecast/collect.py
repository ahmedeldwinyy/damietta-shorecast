"""Download every input into the raw cache.

One request per calendar year keeps the cache auditable (one URL, one hash, one year)
and makes a partial failure easy to retry.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import config
from .httpcache import fetch_json, fetch_text
from .sources import fishbase, openmeteo, osm


def _years(start: str, end: str) -> list[tuple[str, str]]:
    s = date.fromisoformat(start)
    e = date.fromisoformat(end)
    out = []
    y = s.year
    while y <= e.year:
        a = max(s, date(y, 1, 1))
        b = min(e, date(y, 12, 31))
        if a <= b:
            out.append((a.isoformat(), b.isoformat()))
        y += 1
    return out


def collect(offline: bool = False, history_end: str | None = None, log=print,
            stages: tuple[str, ...] = ("openmeteo", "osm", "fishbase"),
            species_slice: tuple[int, int] | None = None) -> dict:
    lat, lon = config.SPOT["lat"], config.SPOT["lon"]
    end = history_end or (date.today() - timedelta(days=1)).isoformat()

    if "openmeteo" in stages:
        _collect_openmeteo(lat, lon, end, offline, log)

    if "osm" in stages:
        log("collecting shoreline geometry from OpenStreetMap")
        _collect_osm(lat, lon, offline)

    if "fishbase" in stages:
        _collect_fishbase(offline, log, species_slice)

    log("collect done")
    return {"history_end": end}


def _collect_openmeteo(lat: float, lon: float, end: str, offline: bool, log) -> None:
    log(f"collecting weather archive {config.WEATHER_START} -> {end}")
    for a, b in _years(config.WEATHER_START, end):
        url = openmeteo.archive_weather_url(lat, lon, a, b)
        fetch_json(url, "openmeteo/weather_archive", f"weather_{a}_{b}.json", offline=offline)
        log(f"  weather {a}..{b}")

    log(f"collecting marine archive {config.MARINE_START} -> {end}")
    for a, b in _years(config.MARINE_START, end):
        url = openmeteo.archive_marine_url(lat, lon, a, b)
        fetch_json(url, "openmeteo/marine_archive", f"marine_{a}_{b}.json", offline=offline)
        log(f"  marine {a}..{b}")

    log("collecting forecast")
    fetch_json(openmeteo.forecast_weather_url(lat, lon), "openmeteo/forecast", "weather_forecast.json", offline=offline)
    fetch_json(openmeteo.forecast_marine_url(lat, lon), "openmeteo/forecast", "marine_forecast.json", offline=offline)

def _collect_fishbase(offline: bool, log, species_slice=None) -> None:
    log("collecting FishBase species pages")
    from .species import SPECIES
    a, b = species_slice if species_slice else (0, len(SPECIES))
    for slug, *_ in SPECIES[a:b]:
        html = fetch_text(fishbase.SUMMARY_URL.format(slug=slug), "fishbase/summary", f"{slug}.html", offline=offline)
        fid = fishbase.fishbase_id(html)
        if not fid:
            log(f"  WARNING no FishBase id for {slug}")
            continue
        fetch_text(fishbase.COUNTRY_URL.format(fid=fid), "fishbase/country", f"{slug}.html", offline=offline)
        log(f"  {slug}")


def _collect_osm(lat: float, lon: float, offline: bool) -> None:
    """Overpass takes the query in the POST body, so it gets its own small fetch path
    that writes the same manifest entry shape as httpcache.fetch."""
    from datetime import datetime, timezone
    import urllib.parse
    import urllib.request

    from .httpcache import DATA_RAW, load_manifest, save_manifest, sha256_bytes

    path = DATA_RAW / "osm" / "coastline.json"
    key = "osm/coastline.json"
    if offline:
        if not path.exists():
            raise RuntimeError("offline mode but no cached OSM response")
        return
    q = osm.overpass_query(lat, lon)
    req = urllib.request.Request(
        osm.OVERPASS_URL,
        data=urllib.parse.urlencode({"data": q}).encode(),
        headers={"User-Agent": "shorecast/1.0 (fishing conditions research)",
                 "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
        status = resp.status
    if not body.lstrip().startswith(b"{"):
        raise RuntimeError("Overpass did not return JSON (the public server is often at capacity)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    m = load_manifest()
    m["entries"][key] = {
        "url": osm.OVERPASS_URL + " POST data=" + " ".join(q.split()),
        "status": status,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": len(body),
        "sha256": sha256_bytes(body),
        "path": "data/raw/osm/coastline.json",
    }
    save_manifest(m)
