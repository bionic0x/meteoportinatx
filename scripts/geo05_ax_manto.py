#!/usr/bin/env python3
"""AX-E4d: model-consistent hourly deposition/ablation with hypothetical hydraulics."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import geo05_ax_acoplamiento as ac
import geo05_ax_hidraulica as ah
import geo05_ax_microclima as ax
import geo05_simulador as gs

# Deliberately fictitious network. Not inferred from the CRC audit or Ax operations.
DEMO = {"capacity_m3": 12000, "initial_storage_m3": 8000, "refill_m3h": 120,
        "max_outflow_m3h": 240, "edf_fraction_of_refill": .5,
        "edf_head_m": 1030, "pump_efficiency": .7,
        "initial_swe_mm": 0.0, "area_per_asset_m2": 1500.0,
        "initial_density_kg_m3": 400.0}
CHECKPOINTS = (24, 48, 72, 120, 240)


def config_checked(raw):
    keys = tuple(DEMO)
    c = {k: ah.nonnegative(raw[k], k) for k in keys}
    if c["initial_storage_m3"] > c["capacity_m3"] or c["edf_fraction_of_refill"] > 1:
        raise ValueError("Invalid reservoir parameters")
    if c["area_per_asset_m2"] <= 0 or c["initial_density_kg_m3"] <= 0:
        raise ValueError("Invalid area or density")
    ah.lift_kwh(0, c["edf_head_m"], c["pump_efficiency"])
    return c


def weather_at(asset, model, i):
    tw = asset.get("tw_by_model_c", {}).get(model, [])
    m = asset.get("meteo_by_model", {}).get(model, {})
    fields = [tw, m.get("t_c", []), m.get("wind_ms", []), m.get("precip_mm", [])]
    if any(i >= len(f) for f in fields):
        return None
    vals = [f[i] for f in fields]
    rad = asset.get("rad21dic")
    if not all(ax.finite(v) for v in vals + [rad]) or min(vals[2], vals[3], rad) < 0:
        return None
    return (*vals, rad)


def pack_step(swe, volume, deposited, weather, hour, p):
    """SWE is kg/m2; volume is m3/m2. Losses mirror E4 parameterization.
    New deposition is added before ablation; volume follows proportional mass loss.
    Compact the mixed layer for one hour, without creating or removing mass.
    """
    tw, t, wind, pr, rad = weather
    available = swe + deposited
    volume += deposited / p["rho_prod"]
    melt = p["ddf_mm_C_dia"] / 24 * max(0, t)
    if 9 <= hour <= 15 and t > -1:
        melt += rad / 7 * (1 - p["albedo"]) / gs.L_F
    if pr > 0 and t > .5:
        melt += pr * 4.18e-3 * t / gs.L_F
    sublimation = p["subl_mm_h_ms"] * wind * max(0, min(1, (t - tw) / 5))
    remaining = max(0, available - melt - sublimation)
    if wind > 7:
        remaining *= 1 - p["redistrib_h"]
    if remaining <= 0 or available <= 0:
        return 0.0, 0.0, available
    volume *= remaining / available
    density = remaining / volume
    # Do not expand an initially denser layer.
    target = max(density, p["rho_max"])
    density = target - (target - density) * math.exp(-1 / p["tau_h"])
    return remaining, remaining / density, available - remaining


def run_model(times, assets, model, params, c):
    area = c["area_per_asset_m2"]
    swe = [c["initial_swe_mm"]] * len(assets)
    vol = [x / c["initial_density_kg_m3"] for x in swe]
    store = c["initial_storage_m3"]
    water = deposited = lost = pump = 0.0
    checkpoints, hourly = {}, []
    initial_mass = sum(swe) * area
    unknown_at = None
    for i, stamp in enumerate(times):
        fields = [weather_at(a, model, i) for a in assets]
        if any(f is None for f in fields):
            unknown_at = stamp
            break
        demand = [gs.f_produccion(f[0], params, params["agua_C"]) * params["q_nom_ls"] * 3.6
                  if f[2] <= params["v_paro_ms"] else 0.0 for f in fields]
        total = sum(demand)
        hydraulic = ah.reservoir_step(store, c["capacity_m3"], c["refill_m3h"],
                                      total, c["max_outflow_m3h"])
        store = hydraulic["end_m3"]
        supplied = hydraulic["delivered_m3"]
        scale = supplied / total if total else 0.0
        hour_deposit = hour_loss = 0.0
        for j, f in enumerate(fields):
            mass = demand[j] * scale * 1000 * params["eta"]
            swe[j], vol[j], loss = pack_step(swe[j], vol[j], mass / area, f,
                                             int(stamp[11:13]), params)
            hour_deposit += mass
            hour_loss += loss * area
        water += supplied
        deposited += hour_deposit
        lost += hour_loss
        pump += ah.lift_kwh(hydraulic["inflow_m3"] * c["edf_fraction_of_refill"],
                            c["edf_head_m"], c["pump_efficiency"])
        retained = sum(swe) * area
        residual = initial_mass + deposited - lost - retained
        if not math.isclose(residual, 0, abs_tol=1e-5 * max(1, i + 1)):
            raise ValueError("Snow mass conservation failure")
        hourly.append({"time": stamp, "water": hydraulic, "deposited_kg": hour_deposit,
                       "loss_kg": hour_loss, "retained_kg": retained})
        if i + 1 in CHECKPOINTS:
            checkpoints[str(i+1)] = {"water_delivered_m3": water, "snow_deposited_kg": deposited,
                                      "snow_lost_kg": lost, "snow_retained_kg": retained,
                                      "mass_residual_kg": residual, "storage_m3": store,
                                      "edf_static_refill_kwh": pump,
                                      "mean_swe_mm": sum(swe) / len(swe),
                                      "mean_depth_cm": sum(vol) / len(vol) * 100}
    return {"known_hours": len(hourly), "unknown_from_utc": unknown_at,
            "checkpoints": {str(h): checkpoints.get(str(h)) for h in CHECKPOINTS},
            "hourly": hourly}


def diagnose(report, raw_config):
    ac.validate_axis(report["times"])
    assets = report["assets"]
    if report.get("kind") not in ("SHADOW", "SYNTHETIC"):
        raise ValueError("Expected labelled E3 input")
    if not assets or len({a["id"] for a in assets}) != len(assets):
        raise ValueError("Missing or duplicate inventory")
    c = config_checked(raw_config)
    models = sorted({m for a in assets for m in a.get("tw_by_model_c", {})})
    results = {s: {m: run_model(report["times"], assets, m, p, c) for m in models}
               for s, p in gs.SUPUESTOS.items()}
    return {"kind": "HYPOTHETICAL_NETWORK", "meteorology_kind": report["kind"],
            "issued_utc": report.get("issued_utc"), "assets": len(assets),
            "network_assumptions": c, "machine_assumptions": gs.SUPUESTOS,
            "scenarios": results, "actual_production_m3": None, "actual_retained_snow": None,
            "limitations": ["Fictitious network and equal non-overlapping influence areas; not verified",
                            "Model-consistent thermal demand and unadjusted 10m wind stop",
                            "No natural snowfall accumulation; empirical losses; no measured initial snowpack",
                            "Missing weather at any asset stops the shared network trajectory",
                            "Static EDF refill energy only; not total energy or operating cost"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meteo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--scenario", type=Path)
    args = parser.parse_args()
    raw = args.meteo.read_bytes()
    source = json.loads(raw)
    if len(source["assets"]) != 141:
        raise ValueError("Expected 141 Ax assets")
    config = DEMO if args.demo else json.loads(args.scenario.read_text(encoding="utf-8"))
    report = diagnose(source, config)
    report["source_sha256"] = hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"kind": report["kind"], "meteorology_kind": report["meteorology_kind"],
                      "scenarios": {s: {m: {"known_hours": r["known_hours"],
                                           "checkpoints": r["checkpoints"]}
                                        for m, r in models.items()}
                                    for s, models in report["scenarios"].items()}}))
    if source["kind"] == "SYNTHETIC" and (not report["scenarios"] or any(
            r["known_hours"] != len(source["times"])
            for models in report["scenarios"].values() for r in models.values())):
        raise ValueError("Synthetic trajectory incomplete")


if __name__ == "__main__":
    main()
