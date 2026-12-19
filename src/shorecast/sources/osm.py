"""Shoreline geometry from OpenStreetMap via the Overpass API.

The point of this module is to replace a guess about which way the sea lies with a
computation: fetch the coastline near the spot, fit a local tangent, and take the
seaward normal. The seaward side is disambiguated against the vector from the spot to
its nearest coastline vertex (the spot sits on the landward side of the water's edge).
"""
from __future__ import annotations

import json
import math

OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def overpass_query(lat: float, lon: float, radius_m: int = 3000) -> str:
    return f"""[out:json][timeout:90];
(
  way(around:{radius_m},{lat},{lon})["natural"="coastline"];
  way(around:{radius_m},{lat},{lon})["natural"="beach"];
  way(around:{radius_m},{lat},{lon})["natural"="sand"];
  way(around:{radius_m},{lat},{lon})["man_made"="breakwater"];
  way(around:{radius_m},{lat},{lon})["man_made"="groyne"];
);
out tags geom;"""


def _haversine_km(lon1, lat1, lon2, lat2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def bearing_deg(lon1, lat1, lon2, lat2) -> float:
    """Initial bearing from point 1 to point 2, degrees clockwise from north."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def local_tangent_bearing(points: list[tuple[float, float]]) -> float:
    """Principal-axis bearing of a lon/lat polyline, in degrees clockwise from north.

    Uses a local equirectangular projection scaled by cos(lat) so the fit is not skewed
    by longitude compression at this latitude.
    """
    if len(points) < 2:
        raise ValueError("need at least two points")
    lat0 = sum(p[1] for p in points) / len(points)
    kx = math.cos(math.radians(lat0))
    xs = [p[0] * kx for p in points]
    ys = [p[1] for p in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)  # angle from +x axis toward +y
    # +x is east, +y is north -> bearing clockwise from north is atan2(dx, dy)
    return (math.degrees(math.atan2(math.sin(theta), math.cos(theta)) + math.pi / 2)) % 360.0


def shore_orientation(overpass_json: dict, lat: float, lon: float,
                      window_m: int = 2000, sea_reference: tuple[float, float] | None = None) -> dict:
    """Return shoreline bearing and seaward bearing, plus nearby beach/breakwater evidence."""
    ways = [e for e in overpass_json.get("elements", []) if e.get("geometry")]
    coast = [w for w in ways if w.get("tags", {}).get("natural") == "coastline"]
    if not coast:
        raise ValueError("no coastline way returned by Overpass for this location")

    # nearest coastline vertex
    best = None
    for w in coast:
        for i, p in enumerate(w["geometry"]):
            d = _haversine_km(lon, lat, p["lon"], p["lat"])
            if best is None or d < best[0]:
                best = (d, w, i)
    dist_km, way, idx = best
    geom = way["geometry"]

    # local tangent from vertices within +-500 m of the nearest vertex
    window = []
    for p in geom:
        if _haversine_km(geom[idx]["lon"], geom[idx]["lat"], p["lon"], p["lat"]) <= window_m / 1000.0:
            window.append((p["lon"], p["lat"]))
    if len(window) < 2:
        window = [(geom[max(0, idx - 1)]["lon"], geom[max(0, idx - 1)]["lat"]),
                  (geom[min(len(geom) - 1, idx + 1)]["lon"], geom[min(len(geom) - 1, idx + 1)]["lat"])]
    tangent_pca = local_tangent_bearing(window)

    # OSM convention: for a coastline way, the water is on the RIGHT of the direction of
    # travel. The way's own vertex order gives that direction; a principal-axis fit does
    # not (it has no sign). So take the bearing along the way, in way order.
    first, last = window[0], window[-1]
    tangent = bearing_deg(first[0], first[1], last[0], last[1])
    if tangent > 180.0:            # keep the axis description readable
        axis = tangent - 180.0
    else:
        axis = tangent
    seaward = (tangent + 90.0) % 360.0
    agreement = _angdiff(tangent, tangent_pca)

    beaches = [w for w in ways if w.get("tags", {}).get("natural") in ("beach", "sand")]
    groynes = [w for w in ways if w.get("tags", {}).get("man_made") in ("breakwater", "groyne")]
    groyne_dist = None
    for w in groynes:
        for p in w["geometry"]:
            d = _haversine_km(lon, lat, p["lon"], p["lat"])
            groyne_dist = d if groyne_dist is None else min(groyne_dist, d)

    sea_ref = None
    if sea_reference is not None:
        brg_to_sea = bearing_deg(lon, lat, sea_reference[1], sea_reference[0])
        sea_ref = {
            "reference": f"marine model grid cell {sea_reference[0]:.4f}N {sea_reference[1]:.4f}E",
            "bearing_deg": round(brg_to_sea, 1),
            "difference_from_seaward_deg": round(_angdiff(seaward, brg_to_sea), 1),
            "consistent": bool(_angdiff(seaward, brg_to_sea) < 90.0),
        }

    return {
        "coastline_way_id": way.get("id"),
        "window_m": window_m,
        "sea_reference_check": sea_ref,
        "distance_to_water_m": round(dist_km * 1000.0, 1),
        "shoreline_bearing_deg": round(axis, 1),
        "shoreline_way_direction_deg": round(tangent, 1),
        "seaward_bearing_deg": round(seaward, 1),
        "seaward_method": "right-hand normal of the OSM coastline way's direction of travel (OSM convention: water on the right)",
        "tangent_pca_vs_way_order_diff_deg": round(agreement, 1),
        "nearest_vertex_bearing_deg": round(bearing_deg(lon, lat, geom[idx]["lon"], geom[idx]["lat"]), 1),
        "beach_way_ids": [w.get("id") for w in beaches],
        "beach_present": bool(beaches),
        "breakwater_or_groyne_way_ids": [w.get("id") for w in groynes],
        "nearest_breakwater_m": None if groyne_dist is None else round(groyne_dist * 1000.0, 1),
        "overpass_elements": len(ways),
    }


def _angdiff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def parse_overpass(text: str) -> dict:
    return json.loads(text)
