"""Conditional IFS72 precipitation witnesses coupled to shared wet enthalpy physics."""
import argparse
import json
import math
import tempfile
from pathlib import Path
from math import fsum

from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_h10_ifs72_coupled_replay import endpoints, interpolate, verify_atmosphere_zip, digest
from alp_h10_ifs72_private_replay import fresh_decode, ATMOSPHERE_SHA, PINS as ATM_PINS
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_ifs72_precipitation_partition import load, bounds, ARTIFACT
from alp_radiation_preserve import ARTIFACTS
from geo05_wet_produced_input import deposit, TOTALS
from geo05_grandvalira_liquid_retention import state, advance, CI, LF
from geo05_grandvalira_turbulent_interval import turbulent
from alp_surface_energy import SIGMA, finite

PINS={**ATM_PINS,"precip":ARTIFACT}
MODES=("AIR_CAPPED","ZERO_C")
NAMES={f"{d}_{p}" for d in ("min","max") for p in ("snow","non_snow","total")}|{
    "reference_l1","min_non_snow_time_moment","max_non_snow_time_moment"}


def witness_intervals(w,rows):
    if len(rows)!=25 or len(w["intervals"])!=24:
        raise ValueError("Incomplete witness")
    snow=[]
    other=[]
    for i,x in enumerate(w["intervals"]):
        s,r,t=(x[k] for k in ("snow_mm","non_snow_mm","total_mm"))
        if x["start_h"]!=3*i or x["end_h"]!=3*(i+1) or not all(finite(v) and v>=0 for v in (s,r,t)) or abs(s+r-t)>1e-8:
            raise ValueError("Invalid joint witness interval")
        snow.append(s)
        other.append(r)
    for j,row in enumerate(rows):
        if set(row)!={"tp","sf"}:
            raise ValueError("Incomplete cumulative source")
        for field,v in (("sf",fsum(snow[:j])),("tp",fsum(snow[:j])+fsum(other[:j]))):
            raw,err=row[field]
            if not all(finite(x) and x>=0 for x in (raw,err)) or abs(v-raw)>err+1e-8:
                raise ValueError("Witness violates cumulative packing bounds")
    expected={"snow":fsum(snow),"non_snow":fsum(other),"total":fsum(snow)+fsum(other)}
    if set(w["totals_mm"])!=set(expected) or any(not finite(w["totals_mm"][k]) or abs(w["totals_mm"][k]-v)>1e-8 for k,v in expected.items()):
        raise ValueError("Witness totals mismatch")
    return list(zip(snow,other))


def simulate(rad,atm,precip,mode,dt):
    if (len(rad)!=24 or len(precip)!=24 or mode not in MODES or type(dt)!=int or dt not in (300,120)
        or any(len(x)!=2 or not all(finite(y) and 0<=y<=1600 for y in x) for x in rad)
        or any(len(x)!=2 or not all(finite(y) and y>=0 for y in x) for x in precip)):
        raise ValueError("Invalid scenario")
    m=100.
    e0=e=-5*CI*m
    totals={k:0. for k in TOTALS}
    elapsed=0
    history=[]
    reason="COMPLETE"
    for i,(sw,lw) in enumerate(rad):
        a,b=atm.get(3*i),atm.get(3*(i+1))
        if a is None or b is None:
            reason="MISSING_ADJACENT_ENDPOINT"
            break
        for offset in range(0,DURATION,dt):
            forcing=interpolate(a,b,(offset+dt/2)/DURATION)
            snow,rain=(v*dt/DURATION for v in precip[i])
            temp=min(0.,forcing["air_c"]) if mode=="AIR_CAPPED" else 0.
            try:
                mn,en,d=deposit(m,e,natural_mass=snow,natural_temp=temp,
                                produced_mass=0.,produced_temp=0.,produced_liquid_fraction=0.)
                _,_,ts=state(mn,en)
                h,_,mdot=turbulent(forcing["air_c"],forcing["dewpoint_c"],forcing["pressure_hpa"],
                                   forcing["wind_ms"],ts,.002)
                q=.2*sw+.99*(lw-SIGMA*(ts+273.15)**4)+h
                mm,ee,x=advance(mn,en,q,mdot*dt,rain,0.,.05,dt)
            except ValueError:
                reason="BUCKET_DOMAIN_REJECTED"
                break
            # A rejected step contributes neither state nor incoming precipitation.
            m,e=mm,ee
            elapsed+=dt
            x.update(d)
            x["refreeze"]+=d["mix_refreeze"]
            for k in totals:
                totals[k]+=x[k]
        ice,liq,t=state(m,e)
        history.append({"elapsed_h":elapsed/3600,"swe_mm":m,"ice_mm":ice,"liquid_mm":liq,"temperature_c":t})
        if reason!="COMPLETE":
            break
    mass=m-100.-totals["natural_mass"]-totals["rain"]-totals["vapor"]+totals["drain"]
    energy=e-e0-totals["natural_enthalpy"]-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]
    if abs(mass)>1e-8 or abs(energy)>1e-4:
        raise ArithmeticError("Mass or energy closure failed")
    complete=elapsed==24*DURATION and reason=="COMPLETE"
    if complete and (abs(totals["natural_mass"]-fsum(x[0] for x in precip))>1e-8 or
                     abs(totals["rain"]-fsum(x[1] for x in precip))>1e-8):
        raise ArithmeticError("Precipitation transfer closure failed")
    return {"dt_seconds":dt,"complete":complete,"termination":reason,"elapsed_seconds":elapsed,
            "final_swe_mm":m,"final_temperature_c":state(m,e)[2],"history":history,"totals":totals,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def build(rad,atm,rows,partition):
    if partition.get("scalar_partition") is not None:
        raise ValueError("No scalar partition selected")
    witnesses=partition["joint_witnesses"]
    if len(witnesses)!=9 or {w["name"] for w in witnesses}!=NAMES:
        raise ValueError("Nine joint witness contract required")
    scenarios={}
    for w in witnesses:
        p=witness_intervals(w,rows)
        for mode in MODES:
            scenarios[w["name"]+";snow_temp="+mode]={str(dt):simulate(rad,atm,p,mode,dt) for dt in (300,120)}
    scenarios["no_precip_baseline"]={str(dt):simulate(rad,atm,[(0.,0.)]*24,"ZERO_C",dt) for dt in (300,120)}
    return {"schema":"geo05-ifs72-precip-wet-replay/1","operational":False,"calibrated":False,
            "actual_swe":None,"actual_runoff":None,"cycle_utc":"2026-12-18T06:00:00Z","native_cell":[42.5,2.],
            "non_snow_phase_hypothesis":"ALL_LIQUID_AT_0C","scenarios":scenarios,
            "limitations":["Non-snow residual not proven rain; all liquid at 0 C is a conditional sensitivity.",
                           "Nine feasible witnesses not an ensemble, probability or response envelope.",
                           "Initial SWE 100, bulk/skin -5 C, albedo .8, neutral C .002, cap .05, ground zero.",
                           "Uniform 3h increments, midpoint atmospheric endpoint interpolation, two snow temperature hypotheses.",
                           "No terrain downscaling, local observations, snowmaking, density, depth or operational claim."]}


def run(root,out):
    paths={k:root/(k+".zip") for k in PINS}
    for k,p in paths.items():
        _,size,sha=ARTIFACTS[PINS[k]]
        if p.stat().st_size!=size or digest(p.read_bytes())!=sha:
            raise ValueError("Unexpected archived input: "+k)
    rows=load(paths["precip"])
    partition=bounds(rows)
    raw=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
    count=fresh_decode(paths["atmosphere"],raw)
    if count!=125:
        raise ValueError("Incomplete atmosphere fresh decode")
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],p,paths["selective"])
        radiation=paired(json.loads(p.read_bytes()))
    result=build(radiation,endpoints(json.loads(raw)),rows,partition)
    result["source_sha256"]={k:ARTIFACTS[aid][2] for k,aid in PINS.items()}
    result["fresh_decoded_fields"]={"precipitation":50,"radiation":48,"atmosphere":count}
    result["joint_witnesses"]=partition["joint_witnesses"]
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    runs=[v for s in result["scenarios"].values() for v in s.values()]
    print(json.dumps({"trials":len(runs),"complete":sum(v["complete"] for v in runs),
                      "max_mass_residual":max(abs(v["mass_residual_kg_m2"]) for v in runs),
                      "max_energy_residual":max(abs(v["energy_residual_j_m2"]) for v in runs),
                      "final_swe_complete_mm":[v["final_swe_mm"] for v in runs if v["complete"]]}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.root,a.out)
