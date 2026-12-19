#!/usr/bin/env python3
"""Conditional net radiation at native IFS grid cells; not a piste snow balance."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from geo05_grandvalira_native_decode import SHA, PARTITION_SHA, POINTS, interval_flux

SIGMA = 5.670374419e-8
EMISSIVITIES = (0.97, 0.99, 1.0)
SECONDS = 10800


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def radiative_scenarios(lw, sw, ta, tb, aa, ab):
    if not all(finite(x) for x in (lw, sw, ta, tb, aa, ab)):
        raise ValueError("Missing or nonfinite radiative input")
    if min(lw, sw) < 0 or not (180 <= ta <= 330 and 180 <= tb <= 330
                              and 0 <= aa <= 1 and 0 <= ab <= 1):
        raise ValueError("Radiative input outside supported range")
    # Exact time average of T^4 under an explicitly linear Kelvin trajectory.
    mean_t4 = sum(ta**(4-k)*tb**k for k in range(5))/5
    blackbody = SIGMA * mean_t4
    scenarios = {}
    for eps in EMISSIVITIES:
        # Grey surface: reflected LW cancels the unabsorbed portion of downward LW.
        net_lw = eps*(lw-blackbody)
        for label, alpha in (("initial", aa), ("final", ab), ("midpoint", (aa+ab)/2)):
            net_sw = (1-alpha)*sw
            net = net_lw+net_sw
            scenarios[f"{eps:.2f}/{label}"] = {"emissivity": eps, "constant_albedo": alpha,
                "net_lw_w_m2": net_lw, "absorbed_sw_w_m2": net_sw,
                "net_radiation_w_m2": net, "net_radiation_mj_m2": net*SECONDS/1e6}
    return {"blackbody_mean_w_m2_linear_skin": blackbody, "scenarios": scenarios,
            "scenario_min_w_m2": min(q["net_radiation_w_m2"] for q in scenarios.values()),
            "scenario_max_w_m2": max(q["net_radiation_w_m2"] for q in scenarios.values())}


def evaluate(decoded):
    if (decoded.get("schema") != "geo05-grandvalira-native-decode/1"
            or decoded.get("operational") is not False
            or decoded.get("source_sha256") != {"ifs": SHA, "partition": PARTITION_SHA}
            or decoded.get("cycle_utc") != "2026-12-18T06:00:00Z"
            or decoded.get("interval_utc") != ["2026-12-18T15:00:00Z", "2026-12-18T18:00:00Z"]):
        raise ValueError("Unexpected decoded evidence contract")
    points = {}
    for lat, lon, key in POINTS:
        q = decoded["points"][key]
        if (q["lat"], q["lon"]) != (lat, lon):
            raise ValueError("Native cell mismatch")
        a, b = q["steps"]["9"], q["steps"]["12"]
        flux = {k: interval_flux(a[k], b[k], 0, 0, 9, 12) for k in ("strd", "ssrd")}
        if any(abs(q["interval_mean_w_m2"][k]-v)>1e-8 for k,v in flux.items()):
            raise ValueError("Accumulation and interval mean differ")
        points[key] = {"lat": lat, "lon": lon, "downward_w_m2": flux,
                       **radiative_scenarios(flux["strd"], flux["ssrd"],
                                             a["skt"], b["skt"], a["asn"], b["asn"])}
    return {"schema": "geo05-native-net-radiation/1", "operational": False,
            "cycle_utc": decoded["cycle_utc"], "interval_utc": decoded["interval_utc"],
            "source_sha256": decoded["source_sha256"], "points": points,
            "turbulent_fluxes": None, "ground_heat": None, "rain_heat": None,
            "snow_energy_balance": None, "actual_melt": None,
            "limitations": ["Linear model skin temperature between two endpoints, not observed snow temperature",
                "Constant initial/final/midpoint snow albedo sensitivity, not a measured trajectory",
                "Grey emissivity scenarios; horizontal native grid cells; no terrain correction",
                "Scenario extrema are not statistical or physical bounds; no snowpack or melt inference"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decoded", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = a.decoded.read_bytes()
    d = evaluate(json.loads(raw))
    d["decoded_sha256"] = hashlib.sha256(raw).hexdigest()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(d, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({k: {"min": q["scenario_min_w_m2"], "max": q["scenario_max_w_m2"],
                        "central": q["scenarios"]["0.99/midpoint"]} for k,q in d["points"].items()}))


if __name__ == "__main__":
    main()
