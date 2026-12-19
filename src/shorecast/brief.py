"""Plain-language summary of the conditions at a spot.

Two entry points:

* ``build_brief()`` reads the built database for the fixed spot.
* ``format_brief()`` takes plain row dicts, so the ad-hoc ``here`` command can reuse
  exactly the same wording for any coordinates.

Every number comes from the caller; nothing is recomputed here, so the brief and the
report cannot disagree.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config

DB_PATH = Path(__file__).resolve().parents[2] / "db" / "shorecast.sqlite"

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
           "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
COMPASS_AR = ["شمال", "شمال شرق", "شرق", "جنوب شرق",
              "جنوب", "جنوب غرب", "غرب", "شمال غرب"]
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

VERDICT_WORDS = {
    "excellent": ("EXCELLENT", "ممتاز"),
    "good": ("GOOD", "كويس"),
    "fair": ("FAIR", "متوسط"),
    "poor": ("POOR", "ضعيف"),
    "bad": ("BAD", "وحش"),
}


def _compass(deg, lang="en"):
    if deg is None:
        return "?"
    if lang == "ar":
        return COMPASS_AR[int((float(deg) % 360) / 45 + 0.5) % 8]
    return COMPASS[int((float(deg) % 360) / 22.5 + 0.5) % 16]


def _human(stamp, lang="en"):
    try:
        d = datetime.fromisoformat(str(stamp)[:16])
    except ValueError:
        return str(stamp)
    if lang == "ar":
        return f"{d.day} {MONTHS_AR[d.month - 1]}، {d:%H:%M}"
    return f"{d:%A} {d.day} {d:%B}, {d:%H:%M}"


def _band(score, cuts=None):
    for cut, name in (cuts or config.BANDS):
        if (score or 0) >= cut:
            return name
    return "bad"


def _num(value, digits=1, unit=""):
    if value is None:
        return "no data"
    try:
        if value != value:  # NaN
            return "no data"
    except TypeError:
        pass
    return f"{value:.{digits}f}{unit}"


def format_brief(fc, windows, name, lat, lon, tz_name, lang="en", cuts=None, now=None):
    """fc: rows (dicts) sorted by local time. windows: ranked window dicts."""
    if not fc:
        return ["No forecast available for this point."]

    tz = ZoneInfo(tz_name)
    now_local = (now.astimezone(tz) if now else datetime.now(tz)).replace(tzinfo=None)

    def parse(stamp):
        return datetime.fromisoformat(str(stamp)[:19])

    current = fc[0]
    for row in fc:
        if parse(row["local_time"]) >= now_local:
            current = row
            break

    horizon = now_local + timedelta(hours=24)
    upcoming = [r for r in fc if now_local <= parse(r["local_time"]) <= horizon] or fc[:24]
    peak = max(upcoming, key=lambda r: r.get("score_base") or 0)
    verdict = _band(peak.get("score_base"), cuts)
    en, ar = VERDICT_WORDS.get(verdict, ("FAIR", "متوسط"))
    unsafe_hours = [r for r in upcoming if r.get("unsafe")]

    future = [w for w in windows if parse(w["start_local"]) >= now_local - timedelta(hours=1)]
    soon = [w for w in future if parse(w["start_local"]) <= horizon]
    best = max(soon, key=lambda w: w["mean_score"]) if soon else None
    later = None if best else (min(future, key=lambda w: parse(w["start_local"])) if future else None)
    best_score = best["mean_score"] if best else (peak.get("score_base") or 0)

    hs = current.get("wave_height")
    period = current.get("wave_period")
    wind_kmh = (current.get("wind_speed_ms") or 0) * 3.6
    direction = _compass(current.get("wind_direction_10m"), lang)
    onshore = (current.get("wind_onshore") or 0) > 0
    sst = current.get("sea_surface_temperature")
    clarity = current.get("clarity_index")
    tide = current.get("tide_range_12h_m")
    if tide is None or tide != tide:
        for row in fc:
            val = row.get("tide_range_12h_m")
            if val is not None and val == val:
                tide = val
                break
    unsafe = bool(current.get("unsafe"))
    gate = current.get("gate_reason")

    if lang == "ar":
        lines = [
            f"حالة البحر والصيد - {name} ({lat:.4f} N, {lon:.4f} E)",
            f"الوقت: {_human(current['local_time'], 'ar')} بالتوقيت المحلي",
            "",
            f"الحكم: يوم {ar} للصيد من الشط (سكور {best_score:.0f} من ١٠٠).",
        ]
        if best:
            lines.append(
                f"أحسن وقت في الـ٢٤ ساعة الجاية: من {_human(best['start_local'], 'ar')} "
                f"لـ {_human(best['end_local'], 'ar')} ({int(best['hours'])} ساعة، متوسط {best['mean_score']:.0f})."
            )
        elif later:
            lines.append(
                f"مفيش نافذة كويسة في الـ٢٤ ساعة الجاية. أقرب واحدة: "
                f"{_human(later['start_local'], 'ar')} لـ {_human(later['end_local'], 'ar')} "
                f"(متوسط {later['mean_score']:.0f})."
            )
        elif not best and not later:
            lines.append("مفيش نافذة توصل للمستوى الكويس في الـ٧ أيام الجايين كمان.")
        lines += [
            "",
            f"الموج: {_num(hs, 2, ' متر')} كل {_num(period, 1, ' ثانية')}.",
            f"الهوا: {_num(wind_kmh, 0, ' كم/س')} من {direction}"
            + ("، جاي من البحر ناحية الشط." if onshore else "، مش جاي من البحر."),
            f"المية: {_num(sst, 1, ' درجة')}، صفاها {_num(clarity, 0)} من ١٠٠.",
            f"المد: فرق {_num(tide, 2, ' متر')} في ١٢ ساعة (توقع بس، مفيش قياس محلي).",
            "",
            "الأمان: " + ("مش آمن - " + str(gate) if unsafe else "آمن، مفيش تحذير.")
            + (f" فيه {len(unsafe_hours)} ساعة خطر في الـ٢٤ ساعة الجاية." if unsafe_hours and not unsafe else ""),
            "",
            "مش محسوب: عمق المية (مفيش خريطة عمق)، التيارات، وارتفاع الموج عند الكسر.",
        ]
        return lines

    lines = [
        f"Shorecast brief - {name} ({lat:.4f} N, {lon:.4f} E)",
        f"Time: {_human(current['local_time'])} local",
        "",
        f"VERDICT: {en} day for shore fishing (score {best_score:.0f}/100).",
    ]
    if best:
        lines.append(
            f"Best window in the next 24 h: {_human(best['start_local'])} to "
            f"{_human(best['end_local'])} ({int(best['hours'])} h, mean {best['mean_score']:.0f})."
        )
    elif later:
        lines.append(
            f"No good window in the next 24 h. Next one: {_human(later['start_local'])} to "
            f"{_human(later['end_local'])} (mean {later['mean_score']:.0f})."
        )
    elif not best and not later:
        lines.append("No window reaches the good band in the next 7 days either.")
    lines += [
        "",
        f"WAVES: {_num(hs, 2, ' m')} every {_num(period, 1, ' s')}.",
        f"WIND: {_num(wind_kmh, 0, ' km/h')} from {direction}"
        + (", onshore (pushing water and bait toward the beach)." if onshore else ", not onshore."),
        f"WATER: {_num(sst, 1, ' C')}, clarity {_num(clarity, 0)}/100.",
        f"TIDE: range {_num(tide, 2, ' m')} over 12 h (forecast only, no local gauge).",
        "",
        "SAFETY: " + ("NOT SAFE - " + str(gate) if unsafe else "safe, no gate triggered.")
        + (f" {len(unsafe_hours)} unsafe hour(s) inside the next 24 h." if unsafe_hours and not unsafe else ""),
        "",
        "NOT MODELLED: water depth (no bathymetry), currents, breaker height.",
    ]
    return lines


def build_brief(db_path=None, lang="en", now=None):
    path = Path(db_path) if db_path else DB_PATH
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        fc = [dict(r) for r in con.execute(
            "SELECT * FROM hourly WHERE series='forecast' ORDER BY local_time")]
        windows = [dict(r) for r in con.execute("SELECT * FROM windows ORDER BY mean_score DESC")]
    finally:
        con.close()
    cuts = None
    build_json = Path(path).resolve().parents[1] / "results" / "build.json"
    if build_json.exists():
        import json
        cuts = [tuple(x) for x in json.loads(build_json.read_text()).get("band_cuts", [])] or None
    return format_brief(fc, windows, config.SPOT["name"], config.SPOT["lat"], config.SPOT["lon"],
                        config.SPOT["timezone"], lang=lang, cuts=cuts, now=now)


def render(db_path=None, lang="en"):
    return "\n".join(build_brief(db_path=db_path, lang=lang))
