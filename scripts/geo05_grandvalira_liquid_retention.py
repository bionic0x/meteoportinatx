#!/usr/bin/env python3
"""One-layer ice/liquid enthalpy bucket, scenario only."""
import argparse
import json
import math
import statistics
from pathlib import Path

from geo05_grandvalira_turbulent_interval import FILES, INTERVAL, load_common, turbulent, radiative

CI=2100.
LF=334000.
LS=2834000.
LV=LS-LF
CW=4186.
DURATION=10800
STEPS=(300,120)


def state(m,e):
    if not math.isfinite(m) or not math.isfinite(e) or m<=0 or e>=m*LF:
        raise ValueError("Depleted ice outside model scope")
    t=min(0.,e/(m*CI))
    if t< -50:
        raise ValueError("Snow temperature outside model scope")
    l=max(0.,e/LF)
    return m-l,l,t


def advance(m,e,nonlatent,dm,rain,tr,cap,dt):
    """Inputs: vapor mass signed, liquid rain mass, nonlatent W/m2; drainage at 0 C."""
    if not all(math.isfinite(x) for x in (m,e,nonlatent,dm,rain,tr,cap,dt)) or rain<0 or not 0<=tr<=30 or not 0<=cap<1 or dt<=0:
        raise ValueError("Invalid bucket input")
    ice,liq,t=state(m,e)
    # Vapor exchanges with wet phase first; excess evaporation draws on ice.
    dl=(max(dm,-liq) if dm<0 else dm) if liq>0 else 0.
    di=dm-dl
    if ice+di<=0:
        raise ValueError("Vapor ice depletion outside scope")
    vapor_heat=LV*dl+LS*di
    vapor_adv=LF*dl+CI*t*di
    rain_enthalpy=rain*(LF+CW*tr)
    mn=m+dm+rain
    en=e+nonlatent*dt+vapor_heat+vapor_adv+rain_enthalpy
    _,ln,_=state(mn,en)
    phase=ln-(liq+dl+rain)
    # cap is fraction of post-drain total mass, not fraction of ice mass.
    drain=max(0.,(ln-cap*mn)/(1-cap))
    mn-=drain
    en-=LF*drain
    _,lf,_=state(mn,en)
    if lf>cap*mn+1e-10:
        raise ValueError("Retention capacity violated")
    return mn,en,{"melt":max(phase,0.),"refreeze":max(-phase,0.),"drain":drain,"vapor":dm,
                  "rain":rain,"heat":nonlatent*dt+vapor_heat,"vapor_adv":vapor_adv,"rain_enthalpy":rain_enthalpy}


def simulate(asset,weather,rain_hourly,swe,initial,cap,dt):
    if type(dt)!=int or dt<=0 or 3600%dt or len(weather)!=4 or len(rain_hourly)!=3 or any(not math.isfinite(x) or x<0 for x in rain_hourly):
        raise ValueError("Incomplete interval")
    e0= -5*CI*swe if initial=="dry" else .02*swe*LF if initial=="wet" else None
    if e0 is None or (initial=="wet" and cap<.02):
        raise ValueError("Invalid initial state")
    m,e=swe,e0
    totals={k:0. for k in ("melt","refreeze","drain","vapor","rain","heat","vapor_adv","rain_enthalpy")}
    for seconds in range(0,DURATION,dt):
        x=(seconds+dt/2)/3600
        i=int(x); w=x-i
        v=[a+(b-a)*w for a,b in zip(weather[i],weather[i+1])]
        _,_,t=state(m,e)
        h,_,mdot=turbulent(v[0],v[1],v[2],v[4],t,.002)
        q=radiative(asset,t)+h
        m,e,a=advance(m,e,q,mdot*dt,rain_hourly[i]*dt/3600,0.,cap,dt)
        for k in totals:
            totals[k]+=a[k]
    ice,liq,t=state(m,e)
    return {"final_swe":m,"final_ice":ice,"final_liquid":liq,"final_temp":t,**totals,
            "mass_residual":m-swe-totals["vapor"]-totals["rain"]+totals["drain"],
            "energy_residual":e-e0-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]}


def evaluate(common,rain):
    if not common:
        raise ValueError("No complete forcing")
    out={}; checks={"mass":0.,"energy":0.,"step_temp":0.,"step_drain":0.}
    for swe in (10.,25.,100.):
        for initial in ("dry","wet"):
            for cap in (.02,.05):
                for rain_mode in ("none","grid"):
                    rows=[]
                    for s,a,w in common:
                        rr=[0.]*3 if rain_mode=="none" else rain[s["cell"]]
                        r=simulate(a,w,rr,swe,initial,cap,STEPS[0])
                        f=simulate(a,w,rr,swe,initial,cap,STEPS[1])
                        rows.append(r)
                        checks["mass"]=max(checks["mass"],abs(r["mass_residual"]),abs(f["mass_residual"]))
                        checks["energy"]=max(checks["energy"],abs(r["energy_residual"]),abs(f["energy_residual"]))
                        checks["step_temp"]=max(checks["step_temp"],abs(r["final_temp"]-f["final_temp"]))
                        checks["step_drain"]=max(checks["step_drain"],abs(r["drain"]-f["drain"]))
                    key=f"swe={swe:g};initial={initial};cap={cap};rain={rain_mode}"
                    out[key]={"count":len(rows),"summary":{k:{"min":min(v),"median":statistics.median(v),"max":max(v)} for k in rows[0] for v in [[r[k] for r in rows]]},
                              "positive_refreeze":sum(r["refreeze"]>1e-9 for r in rows),"positive_drain":sum(r["drain"]>1e-9 for r in rows),
                              "positive_melt":sum(r["melt"]>1e-9 for r in rows),"liquid_remaining":sum(r["final_liquid"]>1e-9 for r in rows)}
    return out,checks


def run(root):
    common,counts,misses,rain=load_common(root)
    results,checks=evaluate(common,rain)
    return {"schema":"geo05-liquid-bucket/1","operational":False,"interval_utc":INTERVAL,
            "source_sha256":{k:v[1] for k,v in FILES.items()},"common_assets":len(common),
            "counts":dict(counts),"missing_endpoint_reasons":dict(misses),"rain_grid_hourly_mm":rain,
            "integration_step_seconds":STEPS,"scenarios":results,"checks":checks,"actual_melt":None,"actual_runoff":None,
            "limitations":["Homogeneous ice/liquid phase equilibrium, prescribed initial SWE and liquid mass fraction",
                "Immediate drainage above hypothetical mass fraction capacity; no preferential flow or hydraulic delay",
                "Grid rain assumed liquid at 0 C, uniform within hour and reaching every assigned asset in the grid-rain scenario only",
                "Vapor exchange wet phase first, explicit step, latent heat of vaporization or sublimation; no calibrated wet-snow transfer",
                "Ground heat zero, no solid precipitation, no snow redistribution, no local observations or operational claim"]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"common_assets":d["common_assets"],"checks":d["checks"],
          "scenarios":{k:{"final_temp":v["summary"]["final_temp"]["median"],"refreeze":v["summary"]["refreeze"]["median"],
                          "liquid_remaining":v["liquid_remaining"],"positive_drain":v["positive_drain"]} for k,v in d["scenarios"].items()}}))
