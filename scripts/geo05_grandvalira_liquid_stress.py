#!/usr/bin/env python3
"""Synthetic wet-snow stress benchmark. No archived weather or observations."""
import argparse
import json
from pathlib import Path

from geo05_grandvalira_liquid_retention import advance, state, CI, LF

# Per segment: duration seconds, nonlatent W/m2, vapor kg/m2/h,
# liquid rain kg/m2/h, rain temperature C. All deliberately hypothetical.
PROFILES = {
    "warm_then_cool": ((10800, 100., 0., 0., 0.), (10800, -80., 0., 0., 0.)),
    "rain_on_cold": ((10800, 0., 0., 1., 4.), (10800, -40., 0., 0., 0.)),
    "warm_wet_rain": ((10800, 80., 0., .5, 5.), (10800, -60., 0., 0., 0.)),
    "isothermal_melt": ((10800, 100., 0., 0., 0.),),
}
CAPS = (.02, .05, .10)
STEPS = (300, 120)


def trajectory(name, cap, dt):
    if name not in PROFILES or type(dt) != int or dt <= 0 or any(p[0] % dt for p in PROFILES[name]):
        raise ValueError("Invalid synthetic profile or step")
    m0 = 25.
    e0 = 0. if name == "isothermal_melt" else (.02*m0*LF if name == "warm_wet_rain" else -5*CI*m0)
    m,e = m0,e0
    totals = {k:0. for k in ("melt","refreeze","drain","vapor","rain","heat","vapor_adv","rain_enthalpy")}
    max_fraction = max(0.,e/LF)/m
    stages=[]
    for duration,q,vapor,rain,tr in PROFILES[name]:
        for _ in range(0,duration,dt):
            m,e,d = advance(m,e,q,vapor*dt/3600,rain*dt/3600,tr,cap,dt)
            for k in totals:
                totals[k] += d[k]
            _,l,_=state(m,e)
            max_fraction=max(max_fraction,l/m)
        ice,l,t=state(m,e)
        stages.append({"ice_kg_m2":ice,"liquid_kg_m2":l,"temperature_c":t,"cumulative_drain_kg_m2":totals["drain"]})
    ice,l,t=state(m,e)
    return {**totals,"initial_swe_kg_m2":m0,"initial_enthalpy_j_m2":e0,
            "final_swe_kg_m2":m,"final_ice_kg_m2":ice,"final_liquid_kg_m2":l,"final_temperature_c":t,
            "max_liquid_fraction":max_fraction,"stages":stages,
            "mass_residual_kg_m2":m-m0-totals["vapor"]-totals["rain"]+totals["drain"],
            "energy_residual_j_m2":e-e0-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]}


def run():
    out={}; checks={"max_mass_residual_kg_m2":0.,"max_energy_residual_j_m2":0.,"max_step_temperature_difference_c":0.,"max_step_drain_difference_kg_m2":0.,"max_capacity_excess":0.,"max_analytic_drain_error_kg_m2":0.}
    for name in PROFILES:
        for cap in CAPS:
            a,b=(trajectory(name,cap,dt) for dt in STEPS)
            out[f"{name};cap={cap:g}"]={"300s":a,"120s":b}
            for v in (a,b):
                checks["max_mass_residual_kg_m2"]=max(checks["max_mass_residual_kg_m2"],abs(v["mass_residual_kg_m2"]))
                checks["max_energy_residual_j_m2"]=max(checks["max_energy_residual_j_m2"],abs(v["energy_residual_j_m2"]))
                checks["max_capacity_excess"]=max(checks["max_capacity_excess"],v["max_liquid_fraction"]-cap)
                if name=="isothermal_melt":
                    # Closed-form oracle; no vapor, rain or cooling.
                    liquid=100.*10800/LF
                    expected=max(0.,(liquid-cap*25.)/(1-cap))
                    checks["max_analytic_drain_error_kg_m2"]=max(checks["max_analytic_drain_error_kg_m2"],abs(v["drain"]-expected))
            checks["max_step_temperature_difference_c"]=max(checks["max_step_temperature_difference_c"],abs(a["final_temperature_c"]-b["final_temperature_c"]))
            checks["max_step_drain_difference_kg_m2"]=max(checks["max_step_drain_difference_kg_m2"],abs(a["drain"]-b["drain"]))
    return {"schema":"geo05-liquid-stress/1","kind":"SYNTHETIC_PHYSICAL_BENCHMARK","operational":False,"profiles":PROFILES,"steps_s":STEPS,"scenarios":out,"checks":checks,"actual_melt":None,"actual_runoff":None}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps(d["checks"]))
