#!/usr/bin/env python3
"""NIVO shadow-only contracts: no operational weights, warnings or ledger writes."""
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def sha(x):
    return isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)


def utc(x):
    t = datetime.fromisoformat(x.replace("Z", "+00:00"))
    if t.utcoffset() is None or t.utcoffset().total_seconds() != 0:
        raise ValueError("explicit UTC required")
    return t


def classify(direction_deg, speed_ms, rh_pct, precip_mm_h, *, constancy):
    """700 hPa FROM direction; label a flow candidate, not precipitation or hazard."""
    args = (direction_deg, speed_ms, rh_pct, precip_mm_h, constancy)
    if not all(finite(x) for x in args):
        return "UNKNOWN"
    if not (0 <= direction_deg < 360 and speed_ms >= 0 and 0 <= rh_pct <= 100
            and precip_mm_h >= 0 and 0 <= constancy <= 1):
        return "UNKNOWN"
    if speed_ms < 2:
        return "WEAK_FLOW"
    if constancy < .5:
        return "MIXED_FLOW"
    sector = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((direction_deg + 22.5) // 45) % 8]
    wet = rh_pct >= 80 and precip_mm_h >= .1
    return sector + ("_MOIST_PRECIP" if wet else "_OTHER")


def inversion(low, high):
    """Point-pair temperature contrast, not a measured continuous vertical profile."""
    if not all(finite(r.get(k)) for r in (low, high) for k in ("z_m", "temperature_c")):
        return None
    if any(r.get("qc") != "PASS" or not sha(r.get("source_sha256")) for r in (low, high)):
        return None
    if utc(low["valid_utc"]) != utc(high["valid_utc"]) or high["z_m"] <= low["z_m"]:
        return None
    dz = high["z_m"] - low["z_m"]
    delta = high["temperature_c"] - low["temperature_c"]
    return {"delta_c": delta, "gradient_c_km": 1000 * delta / dz,
            "inversion_candidate": delta > 0, "promotion": False}


def foehn_candidate(before, after, *, cross_barrier, upwind_moist, descending):
    """Hypothesis only: warming/drying plus independent flow evidence."""
    if any(r.get("qc") != "PASS" or not sha(r.get("source_sha256")) for r in (before, after)):
        return "UNKNOWN"
    if before.get("station") != after.get("station") or not before.get("station"):
        return "UNKNOWN"
    if not all(finite(r.get(k)) for r in (before, after) for k in ("temperature_c", "rh_pct")):
        return "UNKNOWN"
    if not all(0 <= r["rh_pct"] <= 100 for r in (before, after)):
        return "UNKNOWN"
    hours = (utc(after["valid_utc"]) - utc(before["valid_utc"])).total_seconds() / 3600
    if not 0 < hours <= 2 or any(type(x) is not bool for x in (cross_barrier, upwind_moist, descending)):
        return "UNKNOWN"
    signal = after["temperature_c"] - before["temperature_c"] >= 4
    signal = signal and before["rh_pct"] - after["rh_pct"] >= 20
    return "FOEHN_CANDIDATE" if signal and cross_barrier and upwind_moist and descending else "NOT_DETECTED"


def score(rows, expected, *, models, training_events=()):
    """Strict planned denominator; no substitution, tuning, or operational promotion."""
    models = tuple(models)
    if models not in (("m0", "m1", "m2", "m3"), ("h10", "h11", "snowpack", "persistence")):
        raise ValueError("unsupported experiment")
    keys = [tuple(k) for k in expected]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate expected support")
    planned = set(keys)
    seen = set()
    groups = {}
    rejected = {}
    for r in rows:
        key = tuple(r[k] for k in ("event", "station", "variable", "unit", "valid_utc"))
        if key in seen or key not in planned:
            raise ValueError("duplicate or unplanned observation")
        seen.add(key)
        reason = None
        if key[0] in training_events or r.get("split") != "HOLDOUT":
            reason = "NOT_INDEPENDENT"
        elif not all(sha(r.get(k)) for k in ("forcing_sha256", "initial_sha256", "prediction_sha256", "observation_sha256", "protocol_sha256")):
            reason = "MISSING_LINEAGE"
        elif r.get("qc") != "PASS" or r.get("support") != "POINT_MATCHED":
            reason = "QC_OR_SUPPORT"
        elif r.get("observation_class") != "IN_SITU_INDEPENDENT":
            reason = "NOT_OBSERVATION"
        elif not utc(r["freeze_utc"]) < utc(r["valid_utc"]) <= utc(r["obs_available_utc"]):
            reason = "TIME_LEAKAGE"
        elif not all(finite(r.get(k)) for k in ("observed", *models)):
            reason = "MISSING_COMMON_SUPPORT"
        if reason:
            rejected[reason] = rejected.get(reason, 0) + 1
        else:
            groups.setdefault(key[:4], []).append(r)
    accepted = sum(map(len, groups.values()))
    metrics = []
    for key, group in sorted(groups.items()):
        metrics.append({"group": list(key), "n": len(group), "scores": {
            m: {"mae": sum(abs(r[m] - r["observed"]) for r in group) / len(group),
                "bias": sum(r[m] - r["observed"] for r in group) / len(group)}
            for m in models}})
    return {"planned": len(keys), "eligible": accepted, "missing": len(keys) - len(seen),
            "coverage": accepted / len(keys) if keys else 0, "rejections": rejected,
            "groups": metrics, "independent_events": len({k[0] for k in groups}),
            "status": "DESCRIPTIVE_ONLY" if accepted else "UNKNOWN", "promotion": False,
            "ledger_eligible": False}


def inspect_s2m(path, expected_sha256):
    """Read an owner-authorized original locally; metadata only, never observation truth."""
    import netCDF4
    path = Path(path)
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    if not sha(expected_sha256) or digest.hexdigest() != expected_sha256:
        raise ValueError("original hash mismatch")
    with netCDF4.Dataset(path, "r") as ds:
        if "time" not in ds.variables or not getattr(ds.variables["time"], "units", None):
            raise ValueError("missing native temporal coordinates")
        result = {"sha256": digest.hexdigest(), "bytes": path.stat().st_size,
                  "dimensions": {k: len(v) for k, v in ds.dimensions.items()},
                  "variables": {k: {"dimensions": list(v.dimensions), "units": getattr(v, "units", None)}
                                for k, v in ds.variables.items()}}
    return {**result, "status": "NATIVE_METADATA_ONLY", "observation_class": "REANALYSIS",
            "ledger_eligible": False, "promotion": False}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("original", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    print(json.dumps(inspect_s2m(args.original, args.sha256), indent=2))
