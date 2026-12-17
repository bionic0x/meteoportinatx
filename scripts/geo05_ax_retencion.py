#!/usr/bin/env python3
"""AX-E4c: paired-model retention of a standardized hypothetical snow layer."""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from pathlib import Path

import geo05_ax_acoplamiento as ac
import geo05_ax_microclima as ax
import geo05_simulador as gs

HORIZONS = (24, 48, 72)
INITIAL_SWE_MM = 100.0


def layer_retention(times, tw, meteo, radiation, params, initial=INITIAL_SWE_MM):
    """Reuse E4 conservation for complete paired fields; no implicit zero losses."""
    if not ax.finite(initial) or initial < 0:
        raise ValueError("Invalid initial SWE")
    keys = ("t_c", "wind_ms", "precip_mm")
    series = [meteo.get(k, []) for k in keys]
    if len(tw) != len(times) or any(len(v) != len(times) for v in series):
        raise ValueError("Misaligned retention fields")
    if not ax.finite(radiation) or radiation < 0:
        return {str(h): None for h in HORIZONS}
    rows = []
    for i, iso in enumerate(times[:max(HORIZONS)]):
        t, w, pr = (v[i] for v in series)
        if not all(ax.finite(x) for x in (t, tw[i], w, pr)) or w < 0 or pr < 0:
            break
        rows.append({"iso": iso, "t": t, "tw": tw[i], "v": w, "pr": pr})
    out = gs.conservacion(initial, params["rho_prod"], rows, radiation, params, horas=HORIZONS)
    return {str(h): ({"swe_mm": out[h][0], "density_kg_m3": out[h][1],
                      "depth_cm": out[h][2],
                      "retained_pct": 100 * out[h][0] / initial if initial else None}
                     if out[h] is not None else None) for h in HORIZONS}


def diagnose(report):
    ac.validate_axis(report["times"])
    if report.get("kind") not in ("SHADOW", "SYNTHETIC"):
        raise ValueError("Expected labelled E3 input")
    assets = report["assets"]
    if not assets or len({a["id"] for a in assets}) != len(assets):
        raise ValueError("Missing or duplicate inventory")
    results = {}
    for scenario, p in gs.SUPUESTOS.items():
        rows = []
        for a in assets:
            models = {m: layer_retention(report["times"], tw, a["meteo_by_model"][m],
                                         a.get("rad21dic"), p)
                      for m, tw in a["tw_by_model_c"].items()
                      if m in a.get("meteo_by_model", {})}
            rows.append({"id": a["id"], "models": models})
        summary = {}
        for h in map(str, HORIZONS):
            medians = []
            n_models = 0
            for row in rows:
                vals = [m[h]["retained_pct"] for m in row["models"].values() if m[h] is not None]
                n_models += len(vals)
                if vals:
                    medians.append(statistics.median(vals))
            summary[h] = {"assets_with_evidence": len(medians), "asset_model_pairs": n_models,
                          "median_of_asset_medians_pct": statistics.median(medians) if medians else None,
                          "minimum_asset_median_pct": min(medians) if medians else None,
                          "maximum_asset_median_pct": max(medians) if medians else None}
        results[scenario] = {"assets": rows, "summary": summary}
    return {"kind": report["kind"], "initial_layer_swe_mm_assumed": INITIAL_SWE_MM,
            "start_utc": report["times"][0], "issued_utc": report.get("issued_utc"),
            "scenarios": results, "actual_retained_snow": None,
            "limitations": ["Standardized existing hypothetical layer; no production or actual snowpack initialization",
                            "Uses E4 empirical degree-hour, radiation, rain, wind and density assumptions",
                            "Fixed solstice direct potential radiation proxy, not observed net radiation",
                            "Unadjusted model 10m wind, not cannon measurement",
                            "No accumulation during test; incomplete paired fields invalidate later horizons",
                            "Asset medians are descriptive, not calibrated probabilities"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meteo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.meteo.read_bytes()
    source = json.loads(raw)
    if len(source["assets"]) != 141:
        raise ValueError("Expected 141 Ax assets")
    report = diagnose(source)
    report["source_sha256"] = hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(json.dumps({"kind": report["kind"], "scenarios": {
        name: row["summary"] for name, row in report["scenarios"].items()}}))
    if report["kind"] == "SYNTHETIC" and any(
            row["summary"]["72"]["assets_with_evidence"] != 141 for row in report["scenarios"].values()):
        raise ValueError("Incomplete synthetic retention")


if __name__ == "__main__":
    main()
