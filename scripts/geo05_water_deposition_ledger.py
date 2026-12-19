#!/usr/bin/env python3
"""Scenario-only bridge from H10 allocated water to GEO-05 deposited snow."""
import argparse
import json
import math
from pathlib import Path
from alp_resource_constraints import Reservoir, Circuit, Request, dispatch, bounded

WATER_DENSITY=1000.
CI=2100.
LF=334000.


def close(a,b):
    if not math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-8):
        raise ValueError("Mass, water or energy ledger mismatch")


def adapt(allocation, patches, dt_h):
    """Reuse dispatch retention exactly once.

    patches: one nonoverlapping receiving patch per request, declared area,
    produced snow equilibrium temperature and liquid mass fraction.
    Optional airborne_loss_fraction_of_supply partitions the *existing* loss.
    None preserves unresolved loss rather than assuming zero.
    """
    if allocation.get("basis")!="scenario" or allocation.get("calibrated") is not False or allocation.get("actual_production") is not None:
        raise ValueError("Only conditional H10 dispatch supported")
    if not bounded(dt_h,1e-6,1.):
        raise ValueError("Invalid dispatch interval")
    rows=allocation["allocations"]
    ids=[a["id"] for a in rows]
    if len(set(ids))!=len(ids) or set(ids)!=set(patches):
        raise ValueError("Missing or duplicate patch allocation")
    seen=set()
    out=[]
    for a in rows:
        p=patches[a["id"]]
        patch=p["patch_id"]
        area=p["area_m2"]
        f=p["produced_liquid_fraction"]
        t=p["produced_temp_c"]
        split=p["airborne_loss_fraction_of_supply"]
        if not isinstance(patch,str) or not patch or patch in seen:
            raise ValueError("Missing or duplicate receiving patch")
        seen.add(patch)
        if not (bounded(area,1e-6) and bounded(f,0,1) and f<1 and bounded(t,-50,0)) or (f>0 and t!=0):
            raise ValueError("Invalid receiving area or phase")
        if split is not None and not bounded(split,0,1):
            raise ValueError("Invalid loss split")
        for key in ("flow_m3h","water_m3","retained_kg","loss_kg","energy_kwh","machine_kw","pump_kw"):
            if not bounded(a[key]):
                raise ValueError("Unknown or invalid allocated "+key)
        close(a["water_m3"],a["flow_m3h"]*dt_h)
        close(a["energy_kwh"],(a["machine_kw"]+a["pump_kw"])*dt_h)
        supplied=a["water_m3"]*WATER_DENSITY
        deposited=a["retained_kg"]
        loss=a["loss_kg"]
        close(supplied,deposited+loss)
        if split is None:
            airborne=outside=None
        else:
            airborne=supplied*split
            if airborne>loss+1e-8:
                raise ValueError("Airborne loss exceeds total loss already allocated")
            airborne=min(airborne,loss)
            outside=loss-airborne
            close(loss,airborne+outside)
        ice=deposited*(1-f)
        liquid=deposited*f
        close(deposited,ice+liquid)
        out.append({"request_id":a["id"],"patch_id":patch,"area_m2":area,
                    "supply_kg":supplied,"deposited_kg":deposited,"total_loss_kg":loss,
                    "airborne_loss_kg":airborne,"other_non_deposited_kg":outside,
                    "loss_partition_basis":"SCENARIO" if split is not None else "UNKNOWN",
                    "effective_retention":deposited/supplied if supplied>0 else None,
                    "deposited_ice_kg":ice,"deposited_liquid_kg":liquid,
                    "deposition_enthalpy_j":ice*CI*t+liquid*LF,
                    "energy_kwh":a["energy_kwh"],
                    "energy_kwh_per_deposited_tonne":a["energy_kwh"]*1000/deposited if deposited>0 else None,
                    "wet_bucket_input":{"produced_mass":deposited/area,"produced_temp":t,
                                        "produced_liquid_fraction":f},
                    "actual_production":None})
    totals={key:sum(a[key] for a in out) for key in
            ("supply_kg","deposited_kg","total_loss_kg","deposited_ice_kg","deposited_liquid_kg","energy_kwh","deposition_enthalpy_j")}
    for key in ("airborne_loss_kg","other_non_deposited_kg"):
        totals[key]=sum(a[key] for a in out) if all(a[key] is not None for a in out) else None
    if not bounded(allocation["withdrawal_m3"]) or not bounded(allocation["energy_kwh"]):
        raise ValueError("Invalid dispatch totals")
    close(totals["supply_kg"],allocation["withdrawal_m3"]*WATER_DENSITY)
    close(totals["energy_kwh"],allocation["energy_kwh"])
    close(totals["supply_kg"],totals["deposited_kg"]+totals["total_loss_kg"])
    close(totals["deposited_kg"],totals["deposited_ice_kg"]+totals["deposited_liquid_kg"])
    return {"schema":"geo05-water-deposition-ledger/1","operational":False,"calibrated":False,
            "actual_production":None,"basis":"SYNTHETIC_OR_EXPLICIT_SCENARIO","dt_h":dt_h,
            "patches":out,"totals":totals,
            "limitations":["H10 retention is reused, not multiplied by a second efficiency.",
                           "Declared receiving areas assumed nonoverlapping; no geometry validation.",
                           "Airborne loss is a prescribed share of supply; other loss is the remainder, not measured drift.",
                           "Wet bucket input is deposited kg/m2 per interval, not rate or water withdrawn.",
                           "No density, depth, measured efficiency, freezing-in-flight or source-specific retained SWE inferred."]}


def replay():
    results={}
    for retention in (.5,.7,.9):
        for fraction in (0.,.15,.30):
            # Two independent synthetic patches share a water and electrical constraint.
            d=dispatch(Reservoir(20.,20.,2.,0.,12.),[Circuit("C",12.,100.,.75,100.)],
                       [Request("A","C",10.,0.,5.,retention,0),Request("B","C",10.,0.,5.,retention,1)],
                       100.,dt_h=1.)
            patches={k:{"patch_id":k,"area_m2":area,"produced_temp_c":0.,
                        "produced_liquid_fraction":fraction,"airborne_loss_fraction_of_supply":.05}
                     for k,area in (("A",2000.),("B",1000.))}
            results[f"retention={retention:g};f={fraction:g}"]=adapt(d,patches,1.)
    return {"schema":"geo05-water-deposition-synthetic/1","operational":False,"forcing":"SYNTHETIC",
            "scenarios":results}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v["totals"] for k,v in d["scenarios"].items()}))
