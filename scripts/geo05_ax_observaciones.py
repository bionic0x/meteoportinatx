#!/usr/bin/env python3
"""AX-E5b: independent Météo-France hourly observation ingestion (Ariège)."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geo05_ax_forense as af
import geo05_ax_microclima as ax
import geo05_microclima as gm
import pirineo_meta as pm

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


def parse(data, times):
    by = {s: {} for s in STATIONS}
    wanted = set(times)
    duplicates = {s: set() for s in STATIONS}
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
        report[sid] = {"name": STATIONS[sid], "point": point, "rows": len(rows),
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
    observations, extracted = parse(data, times)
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
              "actual_production": None, "skill": None,
              "limitations": ["Station samples, not all cannons",
                              "Short sample, no independent skill demonstration",
                              "Provisional quality 9 reported separately; not used for verification",
                              "No causal inference about opening dates or machine operation"]}
    (args.out_dir / "report.json").write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
    print(json.dumps({"stations": {s: {"point": v["point"], "rows": v["rows"],
                                      "valid_tw_hours": {k: p["valid_tw_hours"] for k, p in v["policies"].items()}}
                                   for s, v in observations.items()},
                      "verification": report["verification"], "errors": errors}))
    if not any(v["policies"]["including_filtered_provisional"]["valid_tw_hours"] for v in observations.values()):
        raise ValueError("No paired instrumental T/RH evidence")


if __name__ == "__main__":
    main()
