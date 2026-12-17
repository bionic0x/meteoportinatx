#!/usr/bin/env python3
"""Ax E4a: mass and energy primitives; scenario only, never infer current supply."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

RHO_W = 1000.0
G = 9.80665
ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs/datos/innivacion/ax-historico-crc-2023.json"


def nonnegative(x, label):
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x < 0:
        raise ValueError(f"{label}: finite nonnegative number required")
    return float(x)


def lift_kwh(volume_m3, head_m, efficiency):
    """Static lift only; excludes friction, distribution and snow gun electricity."""
    v = nonnegative(volume_m3, "volume")
    h = nonnegative(head_m, "head")
    eta = nonnegative(efficiency, "efficiency")
    if not 0 < eta <= 1:
        raise ValueError("Efficiency must be in (0, 1]")
    return RHO_W * G * v * h / (3.6e6 * eta)


def reservoir_step(storage, capacity, inflow, demand, max_outflow):
    """One-hour hypothetical store. Inflow and demand are hourly volumes (m3).
    Refill enters before withdrawal; excess is spill. Missing inputs stay UNKNOWN.
    No assertion that this is the physical network topology of Ax.
    """
    if any(v is None for v in (storage, capacity, inflow, demand, max_outflow)):
        return None
    s, cap, inc, req, limit = (nonnegative(v, name) for v, name in zip(
        (storage, capacity, inflow, demand, max_outflow),
        ("storage", "capacity", "inflow", "demand", "max_outflow")))
    if s > cap:
        raise ValueError("Initial storage exceeds usable capacity")
    spill = max(0.0, s + inc - cap)
    available = min(cap, s + inc)
    delivered = min(available, req, limit)
    end = available - delivered
    return {"start_m3": s, "inflow_m3": inc, "spill_m3": spill,
            "delivered_m3": delivered, "unmet_m3": req - delivered, "end_m3": end}


def historical_diagnostic(reference):
    h = reference["historical"]
    theoretical = lift_kwh(h["water_from_edf_mean_m3"], h["edf_lift_m"], 1.0)
    return {
        "kind": "HISTORICAL_DIAGNOSTIC_NOT_FORECAST",
        "source": reference["source"],
        "historical_water_m3": h["water_mean_m3"],
        "historical_edf_water_m3": h["water_from_edf_mean_m3"],
        "historic_mean_system_kwh_per_m3_water": h["electricity_mean_mwh"] * 1000 / h["water_mean_m3"],
        "edf_static_lift_min_kwh_per_m3": lift_kwh(1, h["edf_lift_m"], 1.0),
        "edf_static_lift_min_mwh": theoretical / 1000,
        "static_min_share_of_historical_system_energy": theoretical / (h["electricity_mean_mwh"] * 1000),
        "edf_static_lift_sensitivity_mwh": {
            str(eta): lift_kwh(h["water_from_edf_mean_m3"], h["edf_lift_m"], eta) / 1000
            for eta in (0.6, 0.7, 0.8)},
        "efficiencies_are_assumptions": True,
        "current": reference["current"],
        "limitations": ["Historic average volumes are not contemporaneous reservoir state",
                        "Static head excludes friction, local pressure and machine power",
                        "No current production or energy forecast without verified constraints"]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    report = historical_diagnostic(reference)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
