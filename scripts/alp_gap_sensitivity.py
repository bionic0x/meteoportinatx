#!/usr/bin/env python3
"""Offline, experimental vertical-gap sensitivity on frozen probe receipts."""
import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime, timedelta

from alp_microclimate import MAX_GAP, column, finite, interpolate

LIMITS = (MAX_GAP, 1750, 2000)
ALTITUDES = tuple(range(1600, 2551, 50))


def evaluate(row, model, acquired):
    if not isinstance(row, dict) or row.get("error") or row.get("utc_offset_seconds") != 0:
        raise ValueError("invalid frozen response")
    if acquired.utcoffset() != timedelta(0):
        raise ValueError("non-UTC acquisition")
    times = [datetime.fromisoformat(t) for t in row["hourly"]["time"]]
    if any(t.tzinfo is not None and t.utcoffset() != timedelta(0) for t in times):
        raise ValueError("non-UTC valid time")
    times = [t.replace(tzinfo=acquired.tzinfo) for t in times]
    if not times or times != sorted(set(times)):
        raise ValueError("invalid time axis")
    cols = [column(row, model, i) for i, t in enumerate(times) if t > acquired]
    scenarios = {}
    for limit in LIMITS:
        by_z = {}
        for z in ALTITUDES:
            values = [interpolate(c, z, max_gap=limit) for c in cols]
            tw = [v["tw_c"] for v in values if v is not None and finite(v.get("tw_c"))]
            by_z[str(z)] = {"known": len(tw), "expected": len(cols),
                            "tw_le_minus2_samples": sum(v <= -2 for v in tw),
                            "tw_le_minus4_samples": sum(v <= -4 for v in tw)}
        scenarios[str(limit)] = {"by_altitude_m": by_z,
                                 "known": sum(v["known"] for v in by_z.values()),
                                 "expected": len(cols) * len(ALTITUDES)}
    return {"future_hours": len(cols), "scenarios": scenarios}


def replay(root):
    receipt_raw = (root / "receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    if receipt.get("schema") != "alp-single-run-probe/2":
        raise ValueError("unsupported receipt schema")
    out = {"schema": "alp-gap-sensitivity/1", "status": "EXPERIMENTAL_OFFLINE",
           "source_receipt_sha256": hashlib.sha256(receipt_raw).hexdigest(),
           "baseline_gap_m": MAX_GAP, "operational": False,
           "notice": "Coverage and threshold samples only; no observed skill or production claim.",
           "models": {}}
    for model, info in receipt["models"].items():
        if not model.replace("_", "").isalnum():
            raise ValueError("invalid model identifier")
        points = {}
        out["models"][model] = {"source_status": info.get("status"), "points": points}
        stable = (info.get("status") == "CAPTURED_UNATTESTED"
                  and info.get("cycle_requested")
                  and info.get("cycle_requested") == info.get("cycle_after"))
        for point, entry in info.get("points", {}).items():
            if not point.replace("_", "").isalnum():
                raise ValueError("invalid point identifier")
            if not stable or not entry.get("response_sha256") or not entry.get("acquired_utc"):
                points[point] = {"status": "UNKNOWN_SOURCE"}
                continue
            raw = (root / f"{model}-{point}.json").read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if digest != entry["response_sha256"]:
                raise ValueError("raw response hash mismatch")
            result = evaluate(json.loads(raw), model, datetime.fromisoformat(entry["acquired_utc"]))
            baseline = result["scenarios"][str(MAX_GAP)]["by_altitude_m"]
            if result["future_hours"] != entry.get("future_hours") or any(
                    v["known"] != entry.get("known_hours_by_altitude_m", {}).get(z)
                    for z, v in baseline.items()):
                raise ValueError("baseline does not reproduce frozen receipt")
            points[point] = {"status": "DIAGNOSTIC", "source_sha256": digest, **result}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    a = parser.parse_args()
    report = replay(a.root)
    a.out.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                     encoding="utf-8")


if __name__ == "__main__":
    main()
