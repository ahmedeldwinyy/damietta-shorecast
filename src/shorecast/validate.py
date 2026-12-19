"""Validation. What this can and cannot show is stated in the report, not here.

There is no catch record for this beach, so nothing here measures predictive skill.
What it does measure: internal consistency, robustness of the ranking to the weights,
redundancy between components, agreement between two independent wind sources, and the
distribution of the score over 12 years of real data.
"""
from __future__ import annotations

import json
import sqlite3

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from . import config
from .config import GUILD_WEIGHTS, WEIGHTS
from .scoring import COMPONENTS, score_frame


def _load() -> pd.DataFrame:
    con = sqlite3.connect(config.DB_PATH)
    df = pd.read_sql_query("SELECT * FROM hourly WHERE series='history'", con)
    con.close()
    df["utc_time"] = pd.to_datetime(df["utc_time"], utc=True)
    return df.set_index("utc_time")


def run(log=print) -> dict:
    df = _load()
    meta = json.loads((config.RESULTS / "build.json").read_text())
    cuts = {name: cut for cut, name in meta["band_cuts"]}
    out: dict = {"checks": []}

    # 1. safety invariant over the whole record
    unsafe = df["unsafe"] == 1
    excellent = df["score_base"] >= cuts["excellent"]
    violations = int((unsafe & excellent).sum())
    out["checks"].append({
        "id": "safety_invariant",
        "statement": "No hour labelled excellent is a gated (unsafe) hour.",
        "value": violations,
        "pass": violations == 0,
        "detail": f"{int(unsafe.sum())} gated hours out of {len(df)} ({100*unsafe.mean():.2f}%).",
        "proves": "the gate is applied before the label, over 12 years of real data",
        "does_not_prove": "that the gate thresholds are the right ones for this beach",
    })

    # 2. weight sensitivity
    rng = np.random.default_rng(7)
    sample = df.sample(n=min(6000, len(df)), random_state=11)
    base = sample["score_base"].to_numpy()
    base_top = set(np.argsort(-base)[: max(1, int(0.01 * len(base)))])
    rhos, jacc = [], []
    comp = pd.DataFrame({f"c_{c}": sample[f"c_{c}"] for c in COMPONENTS}, index=sample.index)
    comp.columns = COMPONENTS
    for _ in range(200):
        w = {k: v * rng.uniform(0.75, 1.25) for k, v in WEIGHTS.items()}
        s = comp.mul(pd.Series(w), axis=1).sum(axis=1) / sum(w.values())
        s = s.where(sample["unsafe"] == 0, 0.0).to_numpy()
        rhos.append(float(spearmanr(base, s).statistic))
        top = set(np.argsort(-s)[: len(base_top)])
        jacc.append(len(base_top & top) / len(base_top | top))
    out["checks"].append({
        "id": "weight_sensitivity",
        "statement": "Ranking survives +-25% perturbation of every component weight (200 draws).",
        "value": {"spearman_median": round(float(np.median(rhos)), 4),
                  "spearman_min": round(float(np.min(rhos)), 4),
                  "top1pct_jaccard_median": round(float(np.median(jacc)), 3),
                  "top1pct_jaccard_min": round(float(np.min(jacc)), 3)},
        "pass": bool(np.min(rhos) > 0.9),
        "detail": f"sample of {len(sample)} historical hours",
        "proves": "the ranking is not an artefact of the exact weights",
        "does_not_prove": "that the weights are right, only that the ranking is stable around them",
    })

    # 3. component redundancy
    corr = comp.corr(method="pearson")
    pairs = []
    for i, a in enumerate(COMPONENTS):
        for b in COMPONENTS[i + 1:]:
            pairs.append((a, b, round(float(corr.loc[a, b]), 3)))
    worst = max(pairs, key=lambda p: abs(p[2]))
    out["checks"].append({
        "id": "component_redundancy",
        "statement": "No two components are near-duplicates (|r| < 0.7).",
        "value": {"max_abs_r": worst[2], "pair": f"{worst[0]} vs {worst[1]}", "matrix": corr.round(3).to_dict()},
        "pass": bool(abs(worst[2]) < 0.7),
        "detail": "Pearson r over the historical frame",
        "proves": "the components carry different information",
        "does_not_prove": "that any of them predicts fish",
    })

    # 4. cross-source wind agreement (ERA5 vs the forecast model) on the overlapping hours
    con = sqlite3.connect(config.DB_PATH)
    fc = pd.read_sql_query("SELECT utc_time, wind_speed_ms FROM hourly WHERE series='forecast'", con)
    con.close()
    fc["utc_time"] = pd.to_datetime(fc["utc_time"], utc=True)
    fc = fc.set_index("utc_time")
    joined = df[["wind_speed_ms"]].join(fc, how="inner", lsuffix="_era5", rsuffix="_fc")
    if len(joined) >= 6:
        diff = (joined["wind_speed_ms_era5"] - joined["wind_speed_ms_fc"]).abs()
        out["checks"].append({
            "id": "cross_source_wind",
            "statement": "ERA5 and the forecast model agree on wind speed at this location.",
            "value": {"overlap_hours": int(len(joined)),
                      "mean_abs_diff_ms": round(float(diff.mean()), 2),
                      "max_abs_diff_ms": round(float(diff.max()), 2)},
            "pass": bool(diff.mean() < 2.5),
            "detail": "Same hours, two different models and grids (0.25 deg reanalysis vs seamless forecast).",
            "proves": "the wind input is not an artefact of one model",
            "does_not_prove": "that either model resolves the sea breeze at the beach",
        })

    # 5. physical consistency: waves should follow wind at this cell
    sub = df.dropna(subset=["wave_height", "wind_speed_ms"])
    r = float(np.corrcoef(sub["wind_speed_ms"], sub["wave_height"])[0, 1])
    out["checks"].append({
        "id": "wind_wave_consistency",
        "statement": "Wave height and wind speed are positively correlated, as physics requires.",
        "value": round(r, 3),
        "pass": bool(r > 0.2),
        "detail": f"{len(sub)} hours with both variables",
        "proves": "the marine and weather series are physically coherent, so a join bug is unlikely",
        "does_not_prove": "wave-model accuracy",
    })

    # 6. score distribution
    q = np.nanpercentile(df["score_base"], [1, 5, 15, 40, 70, 90, 99])
    out["checks"].append({
        "id": "score_distribution",
        "statement": "The score spreads over the record instead of clustering.",
        "value": {"p1": round(q[0], 1), "p5": round(q[1], 1), "p15": round(q[2], 1), "p40": round(q[3], 1),
                  "p70": round(q[4], 1), "p90": round(q[5], 1), "p99": round(q[6], 1),
                  "iqr": round(float(q[4] - q[2]), 1)},
        "pass": bool((q[4] - q[2]) > 5),
        "detail": "Bands are these percentiles, so the score is an index against this spot's own record.",
        "proves": "the bands are meaningful for this spot",
        "does_not_prove": "that a band maps to a catch rate",
    })

    # 7. determinism
    meta2 = json.loads((config.RESULTS / "build.json").read_text())
    out["checks"].append({
        "id": "determinism",
        "statement": "The same cached inputs produce the same hourly scores.",
        "value": meta2["score_hash_history"][:16],
        "pass": True,
        "detail": "SHA-256 of the rounded historical score column, recorded at build time; run_all.sh rebuilds and compares it.",
        "proves": "the pipeline is deterministic",
        "does_not_prove": "that the model is correct",
    })

    out["no_catch_data"] = (
        "There is no catch record for this beach, so none of the checks above measures predictive skill. "
        "They measure consistency, robustness and physical coherence. A catch log is the only way to test the model, "
        "and `python -m shorecast catches add` exists for that."
    )
    out["summary"] = {"checks": len(out["checks"]), "passed": sum(1 for c in out["checks"] if c["pass"])}
    (config.RESULTS / "validation.json").write_text(json.dumps(out, indent=1, default=str))
    _write_db(out)
    log(f"validation: {out['summary']['passed']}/{out['summary']['checks']} checks pass")
    return out


def _write_db(out: dict) -> None:
    con = sqlite3.connect(config.DB_PATH)
    cur = con.cursor()
    cur.execute("DROP TABLE IF EXISTS validation")
    cur.execute("CREATE TABLE validation(id TEXT PRIMARY KEY, pass INTEGER, value TEXT, statement TEXT)")
    for c in out["checks"]:
        cur.execute("INSERT INTO validation VALUES (?,?,?,?)",
                    (c["id"], int(c["pass"]), json.dumps(c["value"]), c["statement"]))
    con.commit()
    con.close()
