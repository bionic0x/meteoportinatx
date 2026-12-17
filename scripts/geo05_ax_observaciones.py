#!/usr/bin/env python3
"""AX-E5b: independent Météo-France hourly observation ingestion (Ariège)."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from collections import Counter
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geo05_ax_forense as af
import geo05_ax_microclima as ax
import geo05_microclima as gm
import pirineo_meta as pm
import geo05_ax_validacion as av

DATASET = "https://www.data.gouv.fr/api/1/datasets/donnees-climatologiques-de-base-horaires/"
STATIONS = {"09032403": "Ax Saquet", "09032001": "Ax-les-Thermes", "09023002": "Ascou Lavail"}
MAX_BYTES = 100_000_000


def select_resource(metadata):
    candidates = []
    for r in metadata.get("resources", []):
        name = (r.get("title") or "").lower()
        if "hor_departement_09_periode_2025-2026" in name:
            candidates.append(r)
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one department 09 resource; got {len(candidates)}")
    return candidates[0]


def number(v):
    try:
        f = float(v)
        return f if ax.finite(f) else None
    except (ValueError, TypeError):
        return None


def accepted(row, field, strict):
    # 0 protected, 1 validated; 9 first-level filtered only.
    allowed = ("0", "1") if strict else ("0", "1", "9")
    return number(row.get(field)) if row.get("Q" + field) in allowed else None


def discover(data, times):
    """Audit the departmental archive, then select nearby candidates by availability only."""
    wanted = {datetime.fromisoformat(t).strftime("%Y%m%d%H") for t in times}
    found = {}
    reader = csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(data)),
                                             encoding="utf-8-sig"), delimiter=";")
    required = {"NUM_POSTE", "AAAAMMJJHH", "T", "QT", "U", "QU", "LAT", "LON", "ALTI"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected observation schema")
    for row in reader:
        if row["AAAAMMJJHH"] not in wanted:
            continue
        sid = row["NUM_POSTE"].zfill(8)
        loc = tuple(number(row[k]) for k in ("LAT", "LON", "ALTI"))
        r = found.setdefault(sid, {"name": row.get("NOM_USUEL") or sid, "locations": set(),
                                   "hours": {}, "duplicates": set()})
        r["locations"].add(loc)
        t = row["AAAAMMJJHH"]
        if t in r["hours"]:
            r["duplicates"].add(t)
        r["hours"][t] = row
    out = {}
    for sid, r in found.items():
        loc = next(iter(r["locations"])) if len(r["locations"]) == 1 else None
        valid = loc and all(v is not None for v in loc) and 42 <= loc[0] <= 44 and 0 <= loc[1] <= 4
        distance = (111.2 * math.hypot(loc[0]-42.7008,
                    (loc[1]-1.8139)*math.cos(math.radians(42.7008)))) if valid else None
        rows = [v for k, v in r["hours"].items() if k not in r["duplicates"]]
        counts = {}
        for label, strict in (("validated_only", True), ("including_filtered_provisional", False)):
            ts = [accepted(v, "T", strict) for v in rows]
            us = [accepted(v, "U", strict) for v in rows]
            counts[label] = {"T": sum(v is not None for v in ts),
                             "RH": sum(v is not None and 0 < v <= 100 for v in us),
                             "paired": sum(t is not None and u is not None and 0 < u <= 100
                                           for t, u in zip(ts, us))}
        out[sid] = {"name": r["name"], "location": list(loc) if valid else None,
                    "distance_from_ax_km": distance, "rows": len(r["hours"]),
                    "duplicates": len(r["duplicates"]), "coverage": counts,
                    "finite_raw_T": sum(number(v.get("T")) is not None for v in rows),
                    "finite_raw_RH": sum(number(v.get("U")) is not None for v in rows),
                    "QT_counts": dict(Counter(v.get("QT") or "missing" for v in rows)),
                    "QU_counts": dict(Counter(v.get("QU") or "missing" for v in rows))}
    # Selection is independent of model errors: within 35 km, nearest usable
    # station in each broad elevation band, with >= 75% strict paired coverage.
    selected = {}
    for lo, hi in ((0, 1000), (1000, 1700), (1700, 3000)):
        eligible = [(sid, v) for sid, v in out.items() if v["location"]
                    and lo <= v["location"][2] < hi and v["distance_from_ax_km"] <= 35
                    and v["coverage"]["validated_only"]["paired"] >= .75 * len(times)]
        if eligible:
            sid, v = min(eligible, key=lambda x: (x[1]["distance_from_ax_km"], x[0]))
            selected[sid] = v["name"]
    return out, selected


def parse(data, times, stations=None):
    stations = STATIONS if stations is None else stations
    by = {s: {} for s in stations}
    wanted = set(times)
    duplicates = {s: set() for s in stations}
    reader = csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(data)),
                                             encoding="utf-8-sig"), delimiter=";")
    required = {"NUM_POSTE", "AAAAMMJJHH", "T", "QT", "U", "QU", "LAT", "LON", "ALTI"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected observation schema")
    for row in reader:
        station = row["NUM_POSTE"].zfill(8)
        if station not in by:
            continue
        try:
            t = datetime.strptime(row["AAAAMMJJHH"], "%Y%m%d%H").replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
        if t not in wanted:
            continue
        if t in by[station]:
            duplicates[station].add(t)
        by[station][t] = row
    report, extracted = {}, []
    for sid, rows in by.items():
        coords = {(number(r["LAT"]), number(r["LON"]), number(r["ALTI"]))
                  for r in rows.values()}
        loc = next(iter(coords)) if len(coords) == 1 else None
        valid_location = loc is not None and all(x is not None for x in loc) and 42 <= loc[0] <= 43 and 1 <= loc[1] <= 3
        point = {"id": sid, "lat": loc[0], "lon": loc[1], "elevation": loc[2]} if valid_location else None
        policies = {}
        for label, strict in (("validated_only", True), ("including_filtered_provisional", False)):
            tw, temp = [], []
            for t in times:
                r = rows.get(t, {})
                T, rh = accepted(r, "T", strict), accepted(r, "U", strict)
                if t in duplicates[sid]:
                    T, rh = None, None
                td = gm.td_desde_hr(T, rh) if T is not None and rh is not None and 0 < rh <= 100 else None
                wet = gm.wet_bulb_psychro(T, td, gm.pressure_hpa_at(point["elevation"])) if point and td is not None else None
                tw.append(wet)
                temp.append(T)
                if not strict and r:
                    extracted.append({"station": sid, "time": t, "T": r["T"], "QT": r["QT"],
                                      "U": r["U"], "QU": r["QU"], "duplicate": t in duplicates[sid]})
            policies[label] = {"valid_tw_hours": sum(v is not None for v in tw),
                               "temperature_c": temp, "tw_c": tw,
                               "nights": {str(th): ax.night_windows(times, tw, th) for th in ax.THRESHOLDS}}
        report[sid] = {"name": stations[sid], "point": point, "rows": len(rows),
                       "duplicate_hours": len(duplicates[sid]), "policies": policies}
    return report, extracted


def compare_observations(observations, models, times):
    """Compare at identical observed coordinates/elevations only; no D0-as-truth."""
    result = {}
    for model, payload in models.items():
        for sid, row in payload.items():
            obs = observations[sid]["policies"]["validated_only"]["nights"]
            forecast = af.summarize(row, observations[sid]["point"], times)
            for lead in ("archived_D1", "archived_D3"):
                for threshold in map(str, ax.THRESHOLDS):
                    pairs = []
                    for night, y in obs[threshold].items():
                        p = forecast[lead]["nights"][threshold].get(night, {}).get("event")
                        if p is not None and y["event"] is not None:
                            pairs.append((p, y["event"]))
                    result.setdefault(model, {}).setdefault(sid, {}).setdefault(lead, {})[threshold] = {
                        "n_paired_nights": len(pairs),
                        "event_accuracy_descriptive": sum(p == y for p, y in pairs)/len(pairs) if pairs else None,
                        "false_positives": sum(p and not y for p, y in pairs),
                        "false_negatives": sum(not p and y for p, y in pairs),
                        "validated_skill": None}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    meta = pm._get_json(DATASET)
    resource = select_resource(meta)
    req = urllib.request.Request(resource["url"], headers={"User-Agent": "MeteoPortinatx research"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Archive exceeds size limit")
    times = af.times_axis()
    inventory, selected = discover(data, times)
    observations, extracted = parse(data, times, {**STATIONS, **selected})
    (args.out_dir / "department-coverage.json").write_text(
        json.dumps({"stations": inventory, "selected": selected,
                    "selection": "Nearest within 35 km per elevation band, >=75% strict paired hours"},
                   allow_nan=False), encoding="utf-8")
    source = {"producer": "Météo-France", "license": "Licence Ouverte 2.0",
              "dataset": DATASET, "resource_id": resource["id"], "resource_url": resource["url"],
              "source_sha256": hashlib.sha256(data).hexdigest(),
              "retrieved_utc": datetime.now(timezone.utc).isoformat()}
    # Preserve the selected original T/U and quality fields, not just derived Tw.
    (args.out_dir / "selected-observations.json").write_text(json.dumps(extracted), encoding="utf-8")
    points = [v["point"] for v in observations.values()
              if v["point"] and v["policies"]["validated_only"]["valid_tw_hours"]]
    models, errors = {}, {}
    if points:
        for model in af.MODELS:
            try:
                payload = pm._get_json(af.source_url(model, points))
                rows = payload if isinstance(payload, list) else [payload]
                if len(rows) != len(points):
                    raise ValueError("Location count mismatch")
                models[model] = {p["id"]: r for p, r in zip(points, rows)}
            except Exception as exc:
                errors[model] = str(exc)
    (args.out_dir / "station-matched-forecasts.json").write_text(json.dumps(models, allow_nan=False), encoding="utf-8")
    report = {"source": source, "times": times, "observations": observations,
              "verification": compare_observations(observations, models, times), "errors": errors,
              "common_support": av.verification(observations, models, times),
              "thermal_contrast": av.thermal_contrast(observations, times),
              "actual_production": None, "skill": None,
              "limitations": ["Station samples, not all cannons",
                              "Short sample, no independent skill demonstration",
                              "Provisional quality 9 reported separately; not used for verification",
                              "No causal inference about opening dates or machine operation"]}
    (args.out_dir / "report.json").write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
    print(json.dumps({"stations": {s: {"point": v["point"], "rows": v["rows"],
                                      "valid_tw_hours": {k: p["valid_tw_hours"] for k, p in v["policies"].items()}}
                                   for s, v in observations.items()},
                      "verification": report["verification"], "errors": errors,
                      "department_station_count": len(inventory), "selected": selected,
                      "common_support_summary": {sid: {lead: {th: {k: v for k,v in row.items() if k != "night_records"}
                                                       for th,row in thresholds.items()} for lead,thresholds in leads.items()}
                                                 for sid,leads in report["common_support"].items()},
                      "thermal_contrast_summary": {k:v for k,v in (report["thermal_contrast"] or {}).items() if k != "pairs"},
                      "nearby_coverage": {k: v for k, v in inventory.items()
                                          if v["distance_from_ax_km"] is not None and v["distance_from_ax_km"] <= 35}}))
    if not any(v["policies"]["including_filtered_provisional"]["valid_tw_hours"] for v in observations.values()):
        raise ValueError("No paired instrumental T/RH evidence")


if __name__ == "__main__":
    main()
