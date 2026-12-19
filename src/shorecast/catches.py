"""Catch log: the missing input.

The model cannot be tested against outcomes without outcomes. This stores a catch
record on the user's machine so that, after enough trips, the score bands can be
compared with real catch rates.
"""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from . import config

LOG = config.ROOT / "data" / "catches.csv"
FIELDS = ["date", "start_local", "end_local", "score_at_start", "guild_targeted",
          "species", "count", "notes"]


def add(date: str, start_local: str, end_local: str, score_at_start: float | None,
        guild_targeted: str, species: str, count: int, notes: str = "") -> Path:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"date": date, "start_local": start_local, "end_local": end_local,
                    "score_at_start": "" if score_at_start is None else score_at_start,
                    "guild_targeted": guild_targeted, "species": species, "count": count,
                    "notes": notes})
    return LOG


def summary() -> dict:
    if not LOG.exists():
        return {"trips": 0}
    with LOG.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    by_score = {}
    for r in rows:
        try:
            s = float(r["score_at_start"])
        except (TypeError, ValueError):
            continue
        band = "high" if s >= 65 else "low"
        by_score.setdefault(band, {"trips": 0, "fish": 0})
        by_score[band]["trips"] += 1
        by_score[band]["fish"] += int(r["count"] or 0)
    return {"trips": len(rows), "by_band": by_score,
            "note": "meaningful only with 30+ trips" if len(rows) < 30 else "enough trips for a first comparison"}
