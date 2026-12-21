#!/usr/bin/env python3
"""Frozen WFJ positive-runoff windows: isolated adaptive H11 shadow, never operational.

Same conditional initial snow state and forcing as #544, no selected phase, no
observed runoff as forcing. Separate original roster and fault-winter sensitivity.
"""
import argparse
import io
import json
import math
import subprocess
import zipfile
from pathlib import Path

import geo_obs_wfj_positive as p
import geo_obs_h11_hydraulic_skin as h
from geo_obs_h11_mass_exchange import totals
from alp_surface_energy import CI, LF
from geo_obs_spatial_operator import canonical, sha

ART = 17339531818
ZIP = "2a88deceab1972b126a21dee332c9a6add7bd3f86c6b5cac67dcf79c1b8d3d25"
PIN = "2a0c1a1e4ef0f4a62598c704fcb79d29c33dd7826c407555d1d7375863a68a52"
PHASES = (1., .5, 0.)
CFL = (.4, .2)
THRESHOLDS = (.1, 1.)
FAULT_WINTERS = (2000, 2005)
AREA = (.9, .1)
# Same two isolated hypotheses used in the frozen March dual-domain pilot.
MODES = {
    "MATRIX": ((1e-4, .05), (1e-4, .05), .1),
    "PREFERENTIAL_ISOLATED": ((1e-4, .05), (5e-3, 0.), .8),
}
MAX_STEPS = 50000
MIN_DT = 1e-5


class Budget(RuntimeError):
    pass


def pinned(path=None):
    raw = Path(path).read_bytes() if path else subprocess.run(
        ["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True, capture_output=True, timeout=120).stdout
    if len(raw) != 141863 or sha(raw) != ZIP:
        raise ValueError("frozen cohort ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("cohort ZIP structure")
        receipt = json.loads(z.read("geo-obs-wfj-positive-snow-conditional.json"))
    digest = receipt.pop("sha256_receipt")
    if digest != PIN or sha(canonical(receipt)) != PIN or receipt["source_sha256"] != p.SOURCE_SHA:
        raise ValueError("frozen cohort receipt")
    if len(receipt["selected_windows"]) != 35:
        raise ValueError("cohort count")
    return receipt


def route(layers, seconds, *, ksat, irreducible, cfl, budget, cos_slope=1.):
    """Reuse exact gravity flux, dynamically bound its mobile-storage derivative."""
    if cfl not in CFL or not 0 < seconds <= 60 or not 0 < cos_slope <= 1:
        raise ValueError("routing parameters")
    current = [dict(x) for x in layers]
    flux = [0.] * len(current)
    runoff = used = 0.
    power = 3. if irreducible > 0 else 1.
    while seconds-used > 1e-9:
        limit = math.inf
        mobile_any = False
        for x in current:
            d = h.diagnose(x)
            pore = max(0., x["depth_m"]-d["ice_kg_m2"]/h.ICE_DENSITY)
            residual = min(pore, irreducible*d["ice_kg_m2"] /
                           ((1.-irreducible)*h.WATER_DENSITY))
            mobile = pore-residual
            mobile_any |= d["liquid_kg_m2"] > residual*h.WATER_DENSITY
            if mobile > 0 and ksat > 0:
                limit = min(limit, mobile/(power*ksat*cos_slope))
        # All original interface fluxes are exactly zero in this state.
        if not mobile_any or ksat == 0:
            break
        ds = min(seconds-used, cfl*limit)
        if cfl*limit < MIN_DT or budget["steps"] >= MAX_STEPS:
            raise Budget("hydraulic stiffness or substep budget")
        current, f, r = h.hydraulic(current, ds, ksat=ksat, irreducible=irreducible,
                                     power=power, cos_slope=cos_slope)
        flux = [a+b for a, b in zip(flux, f)]
        runoff += r
        used += ds
        budget["steps"] += 1
        if math.isfinite(limit):
            budget["max_courant"] = max(budget["max_courant"], ds/limit)
    m0, e0 = totals(layers)
    m1, e1 = totals(current)
    if abs(m1-m0+runoff) > 1e-8 or abs(e1-e0+LF*runoff) > 1e-5:
        raise ArithmeticError("routing closure")
    return current, flux, runoff


def weighted(columns):
    pairs = [totals(col) for col in columns]
    return tuple(math.fsum(a*v[j] for a, v in zip(AREA, pairs)) for j in (0, 1))


def initial_state(first, frozen):
    height = first["HS"]
    observed = first.get("SWE_M")
    use = observed is not None and 50*height <= observed <= 600*height
    mass = observed if use else 300*height
    if use != frozen["initial_swe_observed_same_label_candidate"] or mass != frozen["initial_swe_mm"]:
        raise ValueError("initial state changed")
    return [{"mass_kg_m2": mass*f, "depth_m": height*f, "conductivity_w_m_k": k,
             "enthalpy_j_m2": -mass*f*CI*5.} for f, k in ((.25, .2), (.75, .3))]


def simulate(seq, alt, frozen, phase, mode, cfl):
    spec0, spec1, fraction = MODES[mode]
    initial = initial_state(seq[0][1], frozen)
    columns = [[dict(x) for x in initial] for _ in AREA]
    m0, e0 = weighted(columns)
    budget = {"steps": 0, "max_courant": 0.}
    terms = {k: [] for k in ("snow", "rain", "vapor", "runoff", "external_j_m2")}
    runoff_domain = [0., 0.]
    crossings = {str(v): None for v in THRESHOLDS}
    status, rejection, elapsed = "COMPLETE", None, 0
    points = []
    for (_, a), (end, b) in zip(seq, seq[1:]):
        fa, fb = p.forcing(a, alt), p.forcing(b, alt)
        for t in range(0, 1800, 60):
            f = (t+30)/1800
            met = {k: fa[k]+(fb[k]-fa[k])*f for k in fa}
            sw = a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
            lw = a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
            amount = b["PSUM"]/30
            snow = amount*phase
            rain = amount*(1.-phase)
            rains = (rain*(1.-fraction)/AREA[0], rain*fraction/AREA[1])
            if abs(math.fsum(a0*v for a0, v in zip(AREA, rains))-rain) > 1e-10:
                raise ArithmeticError("area-weighted precipitation")
            trial = []
            for col, spec, liquid in zip(columns, (spec0, spec1), rains):
                def routing(x, dt, *, cos_slope=1., parameters=spec):
                    return route(x, dt, ksat=parameters[0], irreducible=parameters[1],
                                 cfl=cfl, budget=budget, cos_slope=cos_slope)
                try:
                    row = h.step(col, met, sw, lw, snow, liquid, 60, routing=routing)
                except Budget:
                    status = "UNKNOWN_HYDRAULIC_STEP_BUDGET"
                    rejection = {"elapsed_seconds": elapsed, "domain": len(trial)}
                    break
                if row["status"] != "COMPLETE":
                    status = "UNKNOWN_DOMAIN_REJECTED"
                    rejection = {"elapsed_seconds": elapsed, "domain": len(trial),
                                 "reason": row["status"]}
                    break
                trial.append(row)
            if status != "COMPLETE":
                break
            before = math.fsum(runoff_domain)
            # Atomic two-domain step: no partly accepted column.
            columns = [r["layers"] for r in trial]
            for k in terms:
                terms[k].append(math.fsum(a0*r[k] for a0, r in zip(AREA, trial)))
            runoff_domain = [v+a0*r["runoff"] for v, a0, r in zip(runoff_domain, AREA, trial)]
            after = math.fsum(runoff_domain)
            for threshold in THRESHOLDS:
                key = str(threshold)
                if crossings[key] is None and before < threshold <= after:
                    crossings[key] = [elapsed, elapsed+60]
            elapsed += 60
        if status != "COMPLETE":
            break
        skins = [h.skin(col, fb, b["ISWR"], b["ILWR"], 60) for col in columns]
        tss = ((math.fsum(a0*(r["skin_c"]+273.15)**4 for a0, r in zip(AREA, skins)))**.25-273.15
               if all(r is not None for r in skins) else None)
        points.append({"utc": p.utc(end), "lysi_nominal": b["LYSI"],
                       "radiance_equivalent_skin_c": tss,
                       "runoff_cumulative_mm": math.fsum(runoff_domain)})
    m, e = weighted(columns)
    t = {k: math.fsum(v) for k, v in terms.items()}
    mr = m-m0-t["snow"]-t["rain"]-t["vapor"]+t["runoff"]
    er = e-e0-t["external_j_m2"]
    if abs(mr) > 1e-8 or abs(er) > 1e-5 or budget["max_courant"] > cfl+1e-12:
        raise ArithmeticError("coupled closure or CFL")
    if status == "COMPLETE" and (elapsed != 10800 or len(points) != 6):
        raise ArithmeticError("incomplete elapsed time")
    return {"mode": mode, "phase_snow_fraction": phase, "status": status,
            "rejection": rejection, "elapsed_seconds": elapsed, "terms": t,
            "runoff_by_domain_mm": runoff_domain, "modeled_threshold_brackets_s": crossings,
            "mass_residual": mr, "energy_residual": er, "hydraulic": budget, "points": points}


def summarize(windows, exclude):
    result = {}
    cohort = [w for w in windows if not exclude or not w["documented_fault_winter"]]
    for phase in PHASES:
        common, pairs = [], {"legacy_h11": [], "matrix": [], "preferential": [], "persistence": []}
        for w in cohort:
            old = next(r for r in w["legacy"] if r["phase_snow_fraction"] == phase)
            a, b = [next(r for r in w["runs"] if r["mode"] == mode and r["phase_snow_fraction"] == phase)
                    for mode in MODES]
            if any(r["status"] != "COMPLETE" for r in (a, b)) or old["h11_status"] != "COMPLETE":
                continue
            if len(old["points"]) != 6:
                raise ValueError("old endpoints")
            common.append({"window_start_utc": w["window_start_utc"],
                           "nominal_lysi_sum_mm_not_certified": w["nominal_lysi_sum_mm_not_certified"],
                           "legacy_h11_mm": old["h11_runoff_conditional_mm"],
                           "matrix_mm": a["terms"]["runoff"], "preferential_mm": b["terms"]["runoff"]})
            for x, y, z in zip(old["points"], a["points"], b["points"]):
                if not x["utc"] == y["utc"] == z["utc"] or not x["lysi_raw"] == y["lysi_nominal"] == z["lysi_nominal"]:
                    raise ValueError("point support")
                o = x["surface_c"]["obs"]
                v = (x["surface_c"]["h11"], y["radiance_equivalent_skin_c"],
                     z["radiance_equivalent_skin_c"], x["surface_c"]["persistence"])
                if o is not None and all(t is not None for t in v):
                    for key, value in zip(pairs, v):
                        pairs[key].append((value, o))
        result[str(phase)] = {"expected_windows": len(cohort), "common_complete_windows": len(common),
                              "common_cases": common, "surface_nominal_metrics": {k:p.metric(v) for k,v in pairs.items()},
                              "nominal_lysi_not_a_hydraulic_skill_score": True}
    return result


def run(raw, frozen, cfl, checkpoint=None):
    head, _, rows = p.observations(raw)
    if len(rows) != 365664:
        raise ValueError("source roster")
    old = frozen["selected_windows"]
    wanted = {w["window_start_utc"] for w in old}
    indices = {p.utc(t): i for i, (t, _) in enumerate(rows) if p.utc(t) in wanted}
    if set(indices) != wanted or len(wanted) != 35:
        raise ValueError("frozen window identity")
    result = []
    for w in old:
        i = indices[w["window_start_utc"]]
        seq = rows[i:i+7]
        if len(seq) != 7 or p.utc(seq[-1][0]) != w["window_end_utc"] or any(
                y[0]-x[0] != p.STEP for x, y in zip(seq, seq[1:])):
            raise ValueError("frozen interval")
        if not all(all(v.get(k) is not None for k in p.NEEDED) and .1 <= v["HS"] <= 5
                   and 223.15 <= v["TA"] <= 313.15 and 0 < v["RH"] <= 1
                   and 0 <= v["VW"] <= 80 and 0 <= v["ISWR"] <= 1600
                   and 0 <= v["ILWR"] <= 1600 and v["PSUM"] >= 0 for _,v in seq):
            raise ValueError("frozen forcing")
        legacy = w["replay"]["scenarios"]
        for s in legacy:
            if [x["utc"] for x in s["points"]] != [p.utc(t) for t,_ in seq[1:]] or [
                    x["lysi_raw"] for x in s["points"]] != [v["LYSI"] for _,v in seq[1:]]:
                raise ValueError("legacy endpoint identity")
        lysi = [v["LYSI"] for _,v in seq[1:]]
        entry = {"window_start_utc": w["window_start_utc"], "window_end_utc": w["window_end_utc"],
                 "hydrological_year_end": w["hydrological_year_end"], "calendar_regime": w["calendar_regime"],
                 "documented_fault_winter": w["hydrological_year_end"] in FAULT_WINTERS,
                 "nominal_lysi_sum_mm_not_certified": math.fsum(lysi) if all(v is not None for v in lysi) else None,
                 "legacy": legacy, "runs": []}
        for phase in PHASES:
            for mode in MODES:
                entry["runs"].append(simulate(seq, float(head["altitude"].split(";")[0]),
                                              w["replay"], phase, mode, cfl))
        result.append(entry)
        if checkpoint is not None:
            record = {"schema": "wfj-positive-adaptive-window/0.1",
                      "source_sha256": p.SOURCE_SHA, "cohort_receipt_sha256": PIN,
                      "cfl": cfl, "completed_windows": len(result),
                      "physical_validation": False, "ledger_eligible": False, "window": entry}
            record["sha256_receipt"] = sha(canonical(record))
            checkpoint.write(json.dumps(record, separators=(",", ":"), allow_nan=False)+"\n")
            checkpoint.flush()
    return {"schema": "wfj-positive-adaptive-isolated-shadow/0.1", "source_sha256": p.SOURCE_SHA,
            "frozen_cohort_sha256": PIN, "frozen_cohort_zip_sha256": ZIP, "cfl": cfl,
            "thermal_dt_seconds": 60, "phases": PHASES, "modes": MODES, "areas": AREA,
            "windows": result, "summary_original": summarize(result, False),
            "summary_without_fault_winters": summarize(result, True),
            "fault_winter_reference": "https://doi.org/10.1002/2014WR016498",
            "scope": "Conditional cold dry two-layer initialization, phase and preferential fractions not observed or fitted. Same nominal forcing labels, no lateral exchange, no interval-certified lysimeter or physical travel-time skill. Modeled threshold bracket resolution 60s. Paired .4/.2 outputs required for convergence.",
            "physical_validation": False, "ledger_eligible": False, "operational": False}


def self_test():
    x = {"depth_m": .2, "mass_kg_m2": 50., "enthalpy_j_m2": 2.*LF, "conductivity_w_m_k": .2}
    for cfl in CFL:
        q, f, r = route([x], 30., ksat=5e-3, irreducible=0., cfl=cfl,
                        budget={"steps": 0, "max_courant": 0.})
        assert r > 0 and abs(f[0]-r) < 1e-10 and abs(totals(q)[0]-50.+r) < 1e-8
        q, f, r = route([{**x,"enthalpy_j_m2": -50.*CI}], 30., ksat=5e-3,
                        irreducible=0., cfl=cfl, budget={"steps": 0, "max_courant": 0.})
        assert r == 0 and f == [0.]
    print("Adaptive isolated routing controls PASS")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--self-test", action="store_true")
    cli.add_argument("--cfl", type=float, choices=CFL)
    cli.add_argument("--original", type=Path)
    cli.add_argument("--cohort", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--checkpoint", type=Path)
    a = cli.parse_args()
    if a.self_test:
        self_test()
    else:
        if a.cfl is None or a.out is None:
            cli.error("CFL and output required")
        if a.checkpoint is not None:
            with a.checkpoint.open("x", encoding="utf-8") as checkpoint:
                d = run(p.source(a.original), pinned(a.cohort), a.cfl, checkpoint)
        else:
            d = run(p.source(a.original), pinned(a.cohort), a.cfl)
        d["sha256_receipt"] = sha(canonical(d))
        with a.out.open("x", encoding="utf-8") as f:
            json.dump(d, f, allow_nan=False)
            f.write("\n")
        print("Frozen cohort windows", len(d["windows"]), "CFL", a.cfl, "receipt", d["sha256_receipt"])
