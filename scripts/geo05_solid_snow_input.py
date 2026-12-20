#!/usr/bin/env python3
"""Conditional solid deposition into the existing GEO-05 ice/liquid bucket."""
import argparse
import json
import math
from pathlib import Path
from geo05_grandvalira_liquid_retention import state, advance, CI, LF

SOURCES=("natural","produced")
TOTALS=("melt","refreeze","drain","vapor","rain","heat","vapor_adv","rain_enthalpy",
        "natural_mass","produced_mass","natural_enthalpy","produced_enthalpy","mix_refreeze")


def deposit(m,e,natural_mass,natural_temp,produced_mass,produced_temp):
    """Mix prescribed pure solid ice at <=0 C before the atmospheric step."""
    _,liquid,_=state(m,e)
    vals=(natural_mass,natural_temp,produced_mass,produced_temp)
    if not all(type(v) in (int,float) and math.isfinite(v) for v in vals):
        raise ValueError("Missing or nonfinite solid input")
    if min(natural_mass,produced_mass)<0 or not -50<=natural_temp<=0 or not -50<=produced_temp<=0:
        raise ValueError("Invalid pure solid deposition")
    hn=natural_mass*CI*natural_temp
    hp=produced_mass*CI*produced_temp
    mn=m+natural_mass+produced_mass
    en=e+hn+hp
    _,ln,_=state(mn,en)
    return mn,en,{"natural_mass":natural_mass,"produced_mass":produced_mass,
                  "natural_enthalpy":hn,"produced_enthalpy":hp,
                  "mix_refreeze":max(0.,liquid-ln)}


def step(m,e,nonlatent,dm,rain,tr,cap,dt,*,natural_mass,natural_temp,produced_mass,produced_temp):
    mn,en,d=deposit(m,e,natural_mass,natural_temp,produced_mass,produced_temp)
    # Nonlatent flux and vapor input are prescribed for the post-mixing state.
    mn,en,a=advance(mn,en,nonlatent,dm,rain,tr,cap,dt)
    a.update(d)
    a["refreeze"]+=d["mix_refreeze"]
    return mn,en,a


def simulate(*,swe,t0,liquid_fraction,cap,dt,hours,q,rain_rate,rain_temp,vapor_rate,natural_rate,natural_temp,produced_rate,produced_temp):
    values=(swe,t0,liquid_fraction,cap,q,rain_rate,rain_temp,vapor_rate,natural_rate,natural_temp,produced_rate,produced_temp)
    if not all(type(v) in (int,float) and math.isfinite(v) for v in values):
        raise ValueError("Incomplete scenario")
    if (type(dt)!=int or dt not in (300,120) or type(hours)!=int or not 1<=hours<=24
        or swe<=0 or not -50<=t0<=0 or not 0<=liquid_fraction<=cap<1
        or (t0<0 and liquid_fraction>0) or min(rain_rate,natural_rate,produced_rate)<0
        or not 0<=rain_temp<=30 or not -50<=natural_temp<=0 or not -50<=produced_temp<=0):
        raise ValueError("Invalid scenario")
    m=swe
    e0=e=swe*(CI*t0 if t0<0 else LF*liquid_fraction)
    totals={k:0. for k in TOTALS}
    for sec in range(0,hours*3600,dt):
        m,e,a=step(m,e,q,vapor_rate*dt/3600,rain_rate*dt/3600,rain_temp,cap,dt,
                   natural_mass=natural_rate*dt/3600,natural_temp=natural_temp,
                   produced_mass=produced_rate*dt/3600,produced_temp=produced_temp)
        for k in totals:
            totals[k]+=a[k]
    ice,liq,t=state(m,e)
    mass=m-swe-totals["natural_mass"]-totals["produced_mass"]-totals["vapor"]-totals["rain"]+totals["drain"]
    energy=e-e0-totals["natural_enthalpy"]-totals["produced_enthalpy"]-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]
    if abs(mass)>1e-8 or abs(energy)>1e-5:
        raise ArithmeticError("Solid input mass/energy closure failed")
    return {"final_swe_kg_m2":m,"final_ice_kg_m2":ice,"final_liquid_kg_m2":liq,
            "final_temp_c":t,"mass_residual_kg_m2":mass,"energy_residual_j_m2":energy,
            "totals":totals,"remaining_mass_by_origin":None}


def replay():
    base=dict(swe=25.,t0=-5.,liquid_fraction=0.,hours=3,q=0.,rain_rate=0.,rain_temp=0.,vapor_rate=0.,
              natural_rate=0.,natural_temp=-8.,produced_rate=0.,produced_temp=-2.)
    cases={
        "natural_cold":dict(natural_rate=1.),
        "produced_cold":dict(produced_rate=2.),
        "mixed_cold":dict(natural_rate=1.,produced_rate=2.),
        "cold_snow_on_wet":dict(t0=0.,liquid_fraction=.02,natural_rate=2.,natural_temp=-10.),
        "mixed_warm_rain":dict(t0=0.,liquid_fraction=.02,natural_rate=.5,produced_rate=1.,q=80.,rain_rate=.5,rain_temp=4.,vapor_rate=.01),
    }
    out={}
    checks={"mass":0.,"energy":0.,"final_swe_step_difference_mm":0.}
    for name,changes in cases.items():
        for cap in (.02,.05):
            args={**base,**changes,"cap":cap}
            a,b=(simulate(**args,dt=d) for d in (300,120))
            out[f"{name};cap={cap:g}"]={"inputs":args,"300s":a,"120s":b}
            checks["mass"]=max(checks["mass"],abs(a["mass_residual_kg_m2"]),abs(b["mass_residual_kg_m2"]))
            checks["energy"]=max(checks["energy"],abs(a["energy_residual_j_m2"]),abs(b["energy_residual_j_m2"]))
            checks["final_swe_step_difference_mm"]=max(checks["final_swe_step_difference_mm"],abs(a["final_swe_kg_m2"]-b["final_swe_kg_m2"]))
    return {"schema":"geo05-solid-deposition-synthetic/1","operational":False,"forcing":"SYNTHETIC",
            "actual_snowfall":None,"actual_snowmaking":None,"actual_swe":None,"scenarios":out,"checks":checks,
            "limitations":["Pure solid deposited mass only; wet artificial snow needs explicit liquid input and separate production model.",
                           "Sources distinguished in input ledger; homogeneous mixing, no inference of remaining mass by origin.",
                           "No density, depth conversion, compaction, redistribution, bare-ground initialization or snowmaking losses.",
                           "Operator splitting: deposition first, then prescribed atmospheric/rain/vapor step. Synthetic forcing only."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"checks":d["checks"],"scenarios":{k:{"swe":v["120s"]["final_swe_kg_m2"],"temp":v["120s"]["final_temp_c"],"refreeze":v["120s"]["totals"]["refreeze"],"drain":v["120s"]["totals"]["drain"]} for k,v in d["scenarios"].items()}}))
