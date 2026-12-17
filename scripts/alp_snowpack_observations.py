"""H10.1 experimental observation-to-H9 initial-state adapter."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path


def utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    return dt


def number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def initialize(records, piste_id, as_of, max_age_hours=24):
    """Only direct piste observations; no implicit spatial transfer or density."""
    cutoff = utc(as_of)
    if not number(max_age_hours, 0, 168):
        raise ValueError("invalid maximum age")
    accepted, rejected = [], []
    for row in records:
        if not isinstance(row, dict):
            rejected.append({"observation_id": None, "reason": "invalid record"})
            continue
        if row.get("piste_id") != piste_id:
            continue
        try:
            if row.get("kind") != "instrumental" or row.get("qc") != "PASS":
                raise ValueError("not quality-controlled instrumental data")
            if row.get("representativeness") != "direct_piste_sample":
                raise ValueError("not a direct piste sample")
            if not all(isinstance(row.get(k), str) and row[k].strip()
                       for k in ("source", "observation_id", "observed_at", "available_at")):
                raise ValueError("missing provenance")
            observed, available = utc(row["observed_at"]), utc(row["available_at"])
            if not observed <= available <= cutoff or cutoff-observed > timedelta(hours=max_age_hours):
                raise ValueError("future, unavailable or stale observation")
            h, rho = row.get("depth_cm"), row.get("solid_density_kg_m3")
            dh, dr = row.get("depth_uncertainty_cm"), row.get("density_uncertainty_kg_m3")
            liquid, dl = row.get("liquid_mm"), row.get("liquid_uncertainty_mm")
            if not (number(h, 0, 2000) and number(rho, 1, 917)
                    and number(dh, 0, 2000) and number(dr, 0, 917)
                    and number(liquid, 0, 2000) and number(dl, 0, 2000)):
                raise ValueError("missing or invalid measured state/uncertainty")
            # Dry bulk density is solid mass per measured bulk volume.
            # Ice and liquid must fit that same layer, including its pore space.
            occupied = h/100*rho/917 + liquid/1000
            if occupied > h/100 + 1e-10:
                raise ValueError("ice and liquid exceed measured layer volume")
            lo, hi = max(0, h-dh)/100, (h+dh)/100
            rlo, rhi = max(0, rho-dr), min(917, rho+dr)
            accepted.append((observed, row["observation_id"], {
                "state": [h/100*rho, liquid, h/100],
                "swe_bounds_mm": [lo*rlo+max(0, liquid-dl), hi*rhi+liquid+dl],
                "observation": row,
                "status": "OBSERVATION_CONDITIONED_SAMPLE",
                "whole_piste_representative": False,
            }))
        except (ValueError, TypeError, AttributeError) as exc:
            rejected.append({"observation_id": row.get("observation_id"), "reason": str(exc)})
    if not accepted:
        return {"status": "UNKNOWN", "state": None, "rejected": rejected}
    latest = max(x[0] for x in accepted)
    candidates = [x for x in accepted if x[0] == latest]
    if len(candidates) != 1:
        return {"status": "UNKNOWN", "state": None, "rejected": rejected,
                "reason": "ambiguous simultaneous observations"}
    result = candidates[0][2]
    result["rejected"] = rejected
    return result


def build(raw, piste_id, as_of, max_age_hours=24):
    data = json.loads(raw)
    if data.get("schema") != "alp-snow-observations/1" or not isinstance(data.get("records"), list):
        raise ValueError("invalid observation schema")
    return {"schema": "alp-snowpack-init/1", "piste_id": piste_id, "as_of": as_of,
            "source_sha256": hashlib.sha256(raw).hexdigest(), "calibrated": False,
            **initialize(data["records"], piste_id, as_of, max_age_hours)}


def replay_sample(records, piste_id, as_of, axis, forcing):
    """H9 replay of a directly measured sample, only at the interval boundary."""
    from alp_snowpack import run_state_series

    if not axis or len(axis) != len(forcing):
        raise ValueError("invalid forcing axis")
    times = [utc(t) for t in axis]
    if any(b-a != timedelta(hours=1) for a,b in zip(times,times[1:])):
        raise ValueError("noncontiguous forcing axis")
    boundary = times[0]-timedelta(hours=1)
    if not boundary <= utc(as_of) < times[0]:
        raise ValueError("cutoff outside initial interval")
    result = initialize(records, piste_id, as_of)
    if result["state"] is None:
        return {**result, "series": None}
    if utc(result["observation"]["observed_at"]) != boundary:
        return {**result, "status": "UNKNOWN", "state": None, "series": None,
                "reason": "observation not at initial interval boundary; no spin-up"}
    return {**result, "series": run_state_series(forcing, result["state"]),
            "scope": "sample only; conditional natural-only H9 physics"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--piste-id", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.observations.read_bytes(), args.piste_id, args.as_of)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, allow_nan=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
