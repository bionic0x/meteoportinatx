#!/usr/bin/env python3
"""One-layer solid-ice enthalpy and instantaneous melt export, scenario-only."""
import argparse
import json
import math
import statistics
from pathlib import Path

from geo05_grandvalira_turbulent_interval import FILES, INTERVAL, load_common, turbulent, radiative

CI=2100.
LF=334000.
DURATION=10800
STEPS=(300,120)
SWE=(10.,25.,100.)
TEMPS=(-10.,-5.,0.)
GROUND=(-10.,0.,10.)


def advance(m,t,flux,mass_flux,dt):
    """Flux includes latent heat; mass crosses boundary at ice enthalpy CI*t."""
    if not all(math.isfinite(x) for x in (m,t,flux,mass_flux,dt)) or m<=0 or not -50<=t<=0 or dt<=0:
        raise ValueError("Invalid solid snow state")
    dm=mass_flux*dt
    mn=m+dm
    if mn<=0:
        raise ValueError("Snow depletion outside model scope")
    adv=dm*CI*t
    e=m*CI*t+flux*dt+adv
    melt=max(0.,e/LF)
    if melt>=mn:
        raise ValueError("Complete melt outside model scope")
    mn-=melt
    en=e-LF*melt
    tn=en/(mn*CI)
    if not -50<=tn<=1e-10:
        raise ValueError("Temperature outside model scope")
    return mn,min(0.,tn),dm,melt,flux*dt,adv


def simulate(asset,weather,swe,t0,ground,dt):
    if type(dt)!=int or dt<=0 or DURATION%dt or 3600%dt or len(weather)!=4:
        raise ValueError("Invalid interval or integration step")
    m,t=swe,t0
    vapor=melt=heat=adv=0.
    for seconds in range(0,DURATION,dt):
        x=(seconds+dt/2)/3600
        i=int(x); w=x-i
        v=[a+(b-a)*w for a,b in zip(weather[i],weather[i+1])]
        h,le,mdot=turbulent(v[0],v[1],v[2],v[4],t,.002)
        q=radiative(asset,t)+h+le+ground
        m,t,dm,ml,de,da=advance(m,t,q,mdot,dt)
        vapor+=dm; melt+=ml; heat+=de; adv+=da
    initial=swe*CI*t0; final=m*CI*t
    return {"final_swe_kg_m2":m,"final_temp_c":t,"vapor_kg_m2":vapor,"exported_melt_kg_m2":melt,
            "cold_initial_j_m2":-initial,"cold_final_j_m2":-final,"heat_j_m2":heat,"mass_enthalpy_j_m2":adv,
            "mass_residual_kg_m2":m-swe-vapor+melt,"energy_residual_j_m2":final-initial-heat-adv+LF*melt}


def summary(rows):
    return {k:{"min":min(v),"median":statistics.median(v),"max":max(v)} for k in rows[0] for v in [[r[k] for r in rows]]}


def scenarios(common):
    if not common:
        raise ValueError("No paired forcing")
    output={}; max_t=max_melt=max_mass_res=max_energy_res=0.
    for swe in SWE:
        for t0 in TEMPS:
            for ground in GROUND:
                rows=[]; td=[]; md=[]
                for _,a,w in common:
                    r=simulate(a,w,swe,t0,ground,STEPS[0])
                    f=simulate(a,w,swe,t0,ground,STEPS[1])
                    rows.append(r)
                    td.append(abs(r["final_temp_c"]-f["final_temp_c"]))
                    md.append(abs(r["exported_melt_kg_m2"]-f["exported_melt_kg_m2"]))
                    max_mass_res=max(max_mass_res,abs(r["mass_residual_kg_m2"]),abs(f["mass_residual_kg_m2"]))
                    max_energy_res=max(max_energy_res,abs(r["energy_residual_j_m2"]),abs(f["energy_residual_j_m2"]))
                max_t=max(max_t,max(td)); max_melt=max(max_melt,max(md))
                output[f"swe={swe:g};t0={t0:g};ground={ground:g}"]={"count":len(rows),"summary":summary(rows),
                    "melt_positive_count":sum(r["exported_melt_kg_m2"]>1e-9 for r in rows),
                    "final_zero_c_count":sum(abs(r["final_temp_c"])<1e-9 for r in rows),
                    "max_step_temp_difference_c":max(td),"max_step_melt_difference_kg_m2":max(md)}
    return output,{"max_mass_residual_kg_m2":max_mass_res,"max_energy_residual_j_m2":max_energy_res,
                   "max_step_temp_difference_c":max_t,"max_step_melt_difference_kg_m2":max_melt}


def run(root):
    common,counts,misses,rain=load_common(root)
    results,checks=scenarios(common)
    return {"schema":"geo05-cold-content/1","operational":False,"interval_utc":INTERVAL,
            "source_sha256":{k:v[1] for k,v in FILES.items()},"common_assets":len(common),
            "counts":dict(counts),"missing_endpoint_reasons":dict(misses),"rain_grid_hourly_mm":rain,
            "ci_j_kg_k":CI,"lf_j_kg":LF,"integration_step_seconds":STEPS,"scenarios":results,
            "checks":checks,"actual_melt":None,"actual_snow_state":None,
            "limitations":["Hypothetical SWE and uniform initial snow temperature; no measured snow state.",
                "Radiation held at three-hour mean, atmospheric values linearly interpolated; bulk neutral coefficients and Sx fixed.",
                "Ground heat is a scenario; rain, snowfall, conduction within snow, liquid retention/refreeze and advective redistribution excluded.",
                "Instantaneous melt export; phase-solid vapor exchange even at 0 C. Not a forecast of runoff or actual melt."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"common_assets":d["common_assets"],"checks":d["checks"],
          "scenarios":{k:{"median_final_temp_c":v["summary"]["final_temp_c"]["median"],"melt_positive_count":v["melt_positive_count"]} for k,v in d["scenarios"].items()}}))
