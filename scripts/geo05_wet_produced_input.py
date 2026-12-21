#!/usr/bin/env python3
"""Prescribed wet artificial-snow deposition; reuse shared ice/liquid retention."""
import argparse
import json
import math
from pathlib import Path
from geo05_grandvalira_liquid_retention import state, advance, CI, LF

TOTALS=("melt","refreeze","drain","vapor","rain","heat","vapor_adv","rain_enthalpy",
        "natural_mass","produced_mass","produced_ice_input","produced_liquid_input",
        "natural_enthalpy","produced_enthalpy","mix_refreeze")


def finite(*values):
    return all(type(v) in (float,int) and math.isfinite(v) for v in values)


def deposit(m,e,*,natural_mass,natural_temp,produced_mass,produced_temp,produced_liquid_fraction):
    """Natural input is pure ice; wet produced input is ice/water at 0 C.

    All masses are deposited kg/m2, not machine water supply.
    Enthalpy datum is solid ice at 0 C. No source-specific retained mass.
    """
    _,old_liquid,_=state(m,e)
    f=produced_liquid_fraction
    if not finite(natural_mass,natural_temp,produced_mass,produced_temp,f):
        raise ValueError("Missing or nonfinite deposition input")
    if min(natural_mass,produced_mass)<0 or not -50<=natural_temp<=0 or not -50<=produced_temp<=0 or not 0<=f<1:
        raise ValueError("Invalid deposition input")
    if f>0 and produced_temp!=0:
        raise ValueError("Wet equilibrium input must be at 0 C")
    lp=produced_mass*f
    ip=produced_mass-lp
    hn=natural_mass*CI*natural_temp
    hp=ip*CI*produced_temp+LF*lp
    mn=m+natural_mass+produced_mass
    en=e+hn+hp
    _,new_liquid,_=state(mn,en)
    return mn,en,{"natural_mass":natural_mass,"produced_mass":produced_mass,
                  "produced_ice_input":ip,"produced_liquid_input":lp,
                  "natural_enthalpy":hn,"produced_enthalpy":hp,
                  "mix_refreeze":max(0.,old_liquid+lp-new_liquid)}


def step(m,e,nonlatent,dm,rain,tr,cap,dt,**inputs):
    # Atmospheric flux and vapor mass are prescribed for the mixed state.
    mn,en,d=deposit(m,e,**inputs)
    mn,en,a=advance(mn,en,nonlatent,dm,rain,tr,cap,dt)
    a.update(d)
    a["refreeze"]+=d["mix_refreeze"]
    return mn,en,a


def simulate(*,swe,t0,initial_liquid_fraction,cap,dt,hours,q,rain_rate,rain_temp,
             vapor_rate,natural_rate,natural_temp,produced_rate,produced_temp,produced_liquid_fraction):
    if not finite(swe,t0,initial_liquid_fraction,cap,q,rain_rate,rain_temp,vapor_rate,
                  natural_rate,natural_temp,produced_rate,produced_temp,produced_liquid_fraction):
        raise ValueError("Incomplete scenario")
    if (type(dt)!=int or dt not in (300,120) or type(hours)!=int or not 1<=hours<=24
        or swe<=0 or not -50<=t0<=0 or not 0<=initial_liquid_fraction<=cap<1
        or (t0<0 and initial_liquid_fraction>0) or min(rain_rate,natural_rate,produced_rate)<0
        or not 0<=rain_temp<=30):
        raise ValueError("Invalid scenario")
    m=swe
    e0=e=swe*(CI*t0 if t0<0 else LF*initial_liquid_fraction)
    totals={k:0. for k in TOTALS}
    for sec in range(0,hours*3600,dt):
        m,e,a=step(m,e,q,vapor_rate*dt/3600,rain_rate*dt/3600,rain_temp,cap,dt,
                   natural_mass=natural_rate*dt/3600,natural_temp=natural_temp,
                   produced_mass=produced_rate*dt/3600,produced_temp=produced_temp,
                   produced_liquid_fraction=produced_liquid_fraction)
        for k in totals:
            totals[k]+=a[k]
    ice,liq,t=state(m,e)
    mass=m-swe-totals["natural_mass"]-totals["produced_mass"]-totals["vapor"]-totals["rain"]+totals["drain"]
    energy=e-e0-totals["natural_enthalpy"]-totals["produced_enthalpy"]-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]
    if abs(mass)>1e-8 or abs(energy)>1e-5:
        raise ArithmeticError("Wet deposition mass/energy closure failed")
    return {"final_swe_kg_m2":m,"final_ice_kg_m2":ice,"final_liquid_kg_m2":liq,
            "final_temp_c":t,"mass_residual_kg_m2":mass,"energy_residual_j_m2":energy,
            "totals":totals,"remaining_mass_by_origin":None}


def replay():
    base=dict(swe=25.,hours=3,rain_temp=4.,natural_rate=1.,natural_temp=-8.,
              produced_rate=2.,produced_temp=0.)
    cases={
        "cold":dict(t0=-5.,initial_liquid_fraction=0.,q=0.,rain_rate=0.,vapor_rate=0.),
        "wet":dict(t0=0.,initial_liquid_fraction=.02,q=0.,rain_rate=0.,vapor_rate=0.),
        "wet_rain_heat":dict(t0=0.,initial_liquid_fraction=.02,q=80.,rain_rate=.5,vapor_rate=.01),
    }
    out={}
    checks={"mass":0.,"energy":0.,"final_swe_step_difference_mm":0.}
    for name,changes in cases.items():
        for f in (0.,.05,.15,.30):
            for cap in (.02,.05):
                args={**base,**changes,"cap":cap,"produced_liquid_fraction":f}
                a,b=(simulate(**args,dt=d) for d in (300,120))
                out[f"{name};f={f:g};cap={cap:g}"]={"inputs":args,"300s":a,"120s":b}
                checks["mass"]=max(checks["mass"],abs(a["mass_residual_kg_m2"]),abs(b["mass_residual_kg_m2"]))
                checks["energy"]=max(checks["energy"],abs(a["energy_residual_j_m2"]),abs(b["energy_residual_j_m2"]))
                checks["final_swe_step_difference_mm"]=max(checks["final_swe_step_difference_mm"],abs(a["final_swe_kg_m2"]-b["final_swe_kg_m2"]))
    return {"schema":"geo05-wet-produced-deposition-synthetic/1","operational":False,"forcing":"SYNTHETIC",
            "actual_snowfall":None,"actual_snowmaking":None,"actual_swe":None,"actual_runoff":None,
            "scenarios":out,"checks":checks,
            "limitations":["Wet produced input is equilibrium ice/liquid at 0 C with prescribed deposited mass and liquid fraction.",
                           "No machine water flow, efficiency, losses, density, snow depth or source-specific retained mass inferred.",
                           "Homogeneous mixing before shared atmosphere/retention step, no preferential flow or ground initialization.",
                           "No weather observations or calibration; scenario liquid fractions are not manufacturer specifications."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"checks":d["checks"],"scenarios":{k:{"swe":v["120s"]["final_swe_kg_m2"],
                    "temp":v["120s"]["final_temp_c"],"refreeze":v["120s"]["totals"]["refreeze"],
                    "drain":v["120s"]["totals"]["drain"]} for k,v in d["scenarios"].items()}}))
