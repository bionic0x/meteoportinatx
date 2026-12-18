#!/usr/bin/env python3
"""Distance-based per-way profile sensitivity; not skiability or routing."""
import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path


def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def metrics(z):
    # Orient from higher endpoint, not from OSM direction or legal routing.
    if z[-1] > z[0]:
        z = z[::-1]
    uphill = run = peak = 0.0
    for a, b in zip(z, z[1:]):
        d = b - a
        if d > 0:
            uphill += d
            run += d
            peak = max(peak, run)
        elif d < 0:
            run = 0.0
    return {"endpoint_drop_m": z[0] - z[-1], "cumulative_uphill_m": uphill,
            "max_uphill_run_m": peak}


def diagnose(points, step=30.0):
    if not finite(step) or step <= 0:
        raise ValueError("Invalid step")
    if len(points) < 2:
        raise ValueError("Too few points")
    s = [p["distance_m"] for p in points]
    z = [p["z_m"] for p in points]
    if not all(map(finite, s)) or s[0] != 0 or any(b <= a for a, b in zip(s, s[1:])):
        raise ValueError("Invalid distance axis")
    if not all(map(finite, z)):
        return {"status": "UNKNOWN", "scenarios": None}
    # Uniform spacing with the original endpoints; no interpolation across missing DEM.
    n = max(1, math.ceil(s[-1] / step))
    grid = [s[-1] * i / n for i in range(n + 1)]
    values = []
    for t in grid:
        i = min(len(s) - 2, max(0, bisect.bisect_right(s, t) - 1))
        values.append(z[i] + (z[i+1] - z[i]) * (t - s[i]) / (s[i+1] - s[i]))
    scenarios = {"raw": metrics(z), "resampled": metrics(values)}
    for window in (60, 120):
        # Centred moving average in distance; preserve original endpoint heights.
        half = math.floor(window / 2 / (s[-1] / n))
        smooth = [sum(values[max(0, i-half):min(n+1, i+half+1)]) /
                  len(values[max(0, i-half):min(n+1, i+half+1)]) for i in range(n+1)]
        smooth[0], smooth[-1] = z[0], z[-1]
        scenarios[str(window)] = metrics(smooth)
    return {"status": "DIAGNOSTIC", "scenarios": scenarios,
            "max_original_gap_m": max(b-a for a,b in zip(s,s[1:])),
            "resample_step_m": s[-1] / n}


def build(profiles):
    rows = {k: diagnose(v["points"]) for k,v in profiles["profiles"].items()}
    return {"ways": rows, "summary": {"ways": len(rows),
            "complete": sum(v["status"] == "DIAGNOSTIC" for v in rows.values()),
            "operational_skiable_vertical_m": None},
            "limitations": ["Endpoint orientation only; smoothing is a design sensitivity, not new DEM data",
                            "No route permissions, lift links, or skiability inference"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profiles", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = a.profiles.read_bytes()
    report = build(json.loads(raw))
    report["source_sha256"] = hashlib.sha256(raw).hexdigest()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
