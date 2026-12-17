#!/usr/bin/env python3
"""AX-E5a: archived fixed-lead forecasts, retrospective baseline and evidence ledger."""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import geo05_ax_ensemble as ae
import geo05_ax_microclima as ax
import geo05_microclima as gm
import pirineo_meta as pm

START = "2026-11-23"
LAST_NIGHT = "2026-12-15"
LEADS = {"retrospective_day0": "", "archived_D1": "_previous_day1",
         "archived_D3": "_previous_day3"}
MODELS = gm.MODELOS
ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/datos/innivacion/ax-e5-evidence.json"


def times_axis(start=START, last=LAST_NIGHT):
    first = datetime.fromisoformat(start).replace(tzinfo=timezone.utc, hour=17)
    end = datetime.fromisoformat(last).replace(tzinfo=timezone.utc, hour=9) + timedelta(days=1)
    if first >= end:
        raise ValueError("Invalid night interval")
    return [(first + timedelta(hours=i)).isoformat()
            for i in range(int((end - first).total_seconds() // 3600))]


def source_url(model, points):
    hourly = ",".join(v+s for s in LEADS.values() for v in ("temperature_2m", "dew_point_2m"))
    q = {"latitude": ",".join(str(p["lat"]) for p in points),
         "longitude": ",".join(str(p["lon"]) for p in points),
         "elevation": ",".join(str(p["elevation"]) for p in points),
         "hourly": hourly, "models": model, "timezone": "UTC", "start_date": START,
         "end_date": (datetime.fromisoformat(LAST_NIGHT) + timedelta(days=1)).date().isoformat()}
    return "https://previous-runs-api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)


def summarize(row, point, times):
    h = row.get("hourly") or {}
    stamps = [ax.timestamp(t) for t in h.get("time", [])]
    if not stamps or len(stamps) != len(set(stamps)):
        raise ValueError("Missing or duplicate historical timestamps")
    index = {t: i for i, t in enumerate(stamps)}
    out = {}
    for kind, suffix in LEADS.items():
        tv, dv = (h.get(v+suffix) for v in ("temperature_2m", "dew_point_2m"))
        tv = tv if isinstance(tv, list) and len(tv) == len(stamps) else [None] * len(stamps)
        dv = dv if isinstance(dv, list) and len(dv) == len(stamps) else [None] * len(stamps)
        tw = []
        for t in times:
            i = index.get(t)
            v, d = (tv[i], dv[i]) if i is not None else (None, None)
            tw.append(gm.wet_bulb_psychro(v, d, gm.pressure_hpa_at(point["elevation"]))
                      if ax.finite(v) and ax.finite(d) and d <= v else None)
        out[kind] = {"valid_hours": sum(v is not None for v in tw),
                     "nights": {str(th): ax.night_windows(times, tw, th) for th in ax.THRESHOLDS}}
    return out


def evaluate(assets, raw, ledger):
    points = ae.group_assets(assets)
    times = times_axis()
    results, errors = {}, {}
    for model, payload in raw.items():
        try:
            rows = payload if isinstance(payload, list) else [payload]
            if len(rows) != len(points):
                raise ValueError("Location count mismatch")
            results[model] = {p["id"]: summarize(r, p, times) for p, r in zip(points, rows)}
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            errors[model] = str(exc)
    counts = {}
    for m, groups in results.items():
        counts[m] = {}
        for lead in LEADS:
            events = [v["event"] for g in groups.values()
                      for v in g[lead]["nights"]["-2"].values()]
            counts[m][lead] = {"favorable": events.count(True), "unfavorable": events.count(False),
                               "unknown": events.count(None)}
    return {"period": {"first_night": START, "last_night": LAST_NIGHT},
            "points": points, "models": results, "coverage_and_events_tw_le_minus2": counts,
            "errors": errors, "evidence_ledger": ledger,
            "skill": None, "actual_production": None,
            "limitations": ["Fixed-lead archived values are not one frozen full forecast run",
                            "Day0 reconstruction is model data, not observation",
                            "Provider elevation reduction; does not resolve local inversions",
                            "No local instrumental Tw or timestamped machine-operation truth yet",
                            "No model skill or actual production inference from model-model comparisons"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relief-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    assets = gm.leer_activos(args.relief_dir)
    if len(assets) != 141 or len({a["id"] for a in assets}) != 141:
        raise ValueError("Unexpected inventory")
    points = ae.group_assets(assets)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    raw, manifest, failures = {}, {}, {}
    for model in MODELS:
        url = source_url(model, points)
        try:
            raw[model] = pm._get_json(url)
            data = json.dumps(raw[model], ensure_ascii=False, allow_nan=False).encode()
            name = model + ".json"
            (args.out_dir / name).write_bytes(data)
            manifest[model] = {"url": url, "file": name, "sha256": hashlib.sha256(data).hexdigest(),
                               "retrieved_utc": datetime.now(timezone.utc).isoformat()}
        except Exception as exc:
            failures[model] = str(exc)
    report = evaluate(assets, raw, json.loads(LEDGER.read_text(encoding="utf-8")))
    report["source_manifest"] = manifest
    report["fetch_errors"] = failures
    (args.out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, allow_nan=False),
                                             encoding="utf-8")
    print(json.dumps({"coverage": report["coverage_and_events_tw_le_minus2"],
                      "errors": report["errors"], "fetch_errors": failures}))
    if not any(r["valid_hours"] for groups in report["models"].values()
               for leads in groups.values() for r in leads.values()):
        raise ValueError("No archived weather evidence")


if __name__ == "__main__":
    main()
