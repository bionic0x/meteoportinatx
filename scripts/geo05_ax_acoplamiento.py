#!/usr/bin/env python3
"""Ax E4b: hourly thermal water demand and explicit hydraulic scenarios, in shadow."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import geo05_ax_hidraulica as ah
import geo05_ax_microclima as ax
import geo05_simulador as gs


def demand_bounds(values, params):
    """Bounds for nominal thermal demand only, not delivered water or snow."""
    nominal = params["q_nom_ls"] * 3.6
    known = [gs.f_produccion(v, params, params["agua_C"]) * nominal
             for v in values if ax.finite(v)]
    missing = len(values) - len(known)
    return {"known_m3": sum(known), "possible_upper_m3": sum(known) + missing * nominal,
            "known_assets": len(known), "unknown_assets": missing}


def validate_axis(times):
    stamps = [datetime.fromisoformat(t) for t in times]
    if not stamps or any(t.utcoffset() != timedelta(0) for t in stamps):
        raise ValueError("Nonempty UTC axis required")
    if any(b - a != timedelta(hours=1) for a, b in zip(stamps, stamps[1:])):
        raise ValueError("Non-contiguous axis")


def scenario_delivery(demands, config, params):
    """Hypothetical store with explicit parameters. Unknown demand stops trajectory."""
    required = ("capacity_m3", "initial_storage_m3", "refill_m3h", "max_outflow_m3h",
                "edf_fraction_of_refill", "edf_head_m", "pump_efficiency")
    if config is None or any(config.get(k) is None for k in required):
        return {"status": "UNKNOWN", "reason": "No complete explicit hydraulic scenario"}
    c = {k: ah.nonnegative(config[k], k) for k in required}
    if c["edf_fraction_of_refill"] > 1:
        raise ValueError("EDF fraction must not exceed one")
    ah.lift_kwh(0, c["edf_head_m"], c["pump_efficiency"])
    if c["initial_storage_m3"] > c["capacity_m3"]:
        raise ValueError("Initial storage exceeds capacity")
    storage = c["initial_storage_m3"]
    rows = []
    for d in demands:
        if storage is None or d["unknown_assets"]:
            storage = None
            rows.append(None)
            continue
        r = ah.reservoir_step(storage, c["capacity_m3"], c["refill_m3h"],
                              d["known_m3"], c["max_outflow_m3h"])
        storage = r["end_m3"]
        r["edf_refill_static_kwh"] = ah.lift_kwh(
            r["inflow_m3"] * c["edf_fraction_of_refill"], c["edf_head_m"], c["pump_efficiency"])
        r["deposited_snow_mass_kg_assumed"] = r["delivered_m3"] * 1000 * params["eta"]
        rows.append(r)
    return {"status": "HYPOTHETICAL", "parameters": c, "hourly": rows,
            "known_hours": sum(r is not None for r in rows),
            "note": "No wind stop, no machine electricity, no verified network or current supply. "
                    "Unknown thermal demand invalidates subsequent storage trajectory."}


def couple(meteo, config=None):
    times, assets = meteo["times"], meteo["assets"]
    validate_axis(times)
    if meteo.get("kind") not in ("SHADOW", "SYNTHETIC"):
        raise ValueError("Expected labelled E3 input")
    if not assets or len({a["id"] for a in assets}) != len(assets):
        raise ValueError("Missing or duplicate inventory")
    for a in assets:
        if len(a["tw_median_c"]) != len(times):
            raise ValueError("Misaligned asset series")
    result = {}
    for name, p in gs.SUPUESTOS.items():
        hourly = [demand_bounds([a["tw_median_c"][i] for a in assets], p)
                  for i in range(len(times))]
        result[name] = {"hourly_thermal_demand": hourly,
                        "known_thermal_demand_sum_m3": sum(r["known_m3"] for r in hourly),
                        "possible_upper_sum_m3": sum(r["possible_upper_m3"] for r in hourly),
                        "known_asset_hours": sum(r["known_assets"] for r in hourly),
                        "unknown_asset_hours": sum(r["unknown_assets"] for r in hourly),
                        "hydraulic_delivery": scenario_delivery(hourly, config, p),
                        "actual_production_m3": None, "actual_energy_kwh": None,
                        "retention_24_48_72h": None}
    return {"kind": "SYNTHETIC" if meteo["kind"] == "SYNTHETIC" else "SHADOW",
            "source_issued_utc": meteo.get("issued_utc"), "times": times,
            "asset_count": len(assets), "scenarios": result, "assumptions": gs.SUPUESTOS,
            "limitations": ["Thermal demand only, no wind constraints or machine inventory verification",
                            "All mapped assets assumed eligible; no operational scheduling or fleet scaling",
                            "No actual supply, energy or retained snow forecast",
                            "Historic CRC parameters never fill current network constraints",
                            "Generic E4 pump coefficient is not used for Ax"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meteo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scenario", type=Path)
    args = parser.parse_args()
    raw = args.meteo.read_bytes()
    meteo = json.loads(raw)
    if len(meteo["assets"]) != 141:
        raise ValueError("Expected Ax inventory of 141 assets")
    config = json.loads(args.scenario.read_text()) if args.scenario else None
    report = couple(meteo, config)
    report["source_sha256"] = hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"kind": report["kind"], "asset_count": report["asset_count"],
                      "scenarios": {k: {x: v[x] for x in ("known_asset_hours", "unknown_asset_hours",
                                                          "known_thermal_demand_sum_m3", "possible_upper_sum_m3")}
                                    for k, v in report["scenarios"].items()}}))


if __name__ == "__main__":
    main()
