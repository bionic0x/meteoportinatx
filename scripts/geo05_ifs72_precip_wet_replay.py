"""Conditional IFS72 precipitation witnesses coupled to shared wet enthalpy physics."""
import argparse
import json
import tempfile
from pathlib import Path
from math import fsum

from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_h10_ifs72_coupled_replay import endpoints, interpolate, verify_atmosphere_zip, digest
from alp_h10_ifs72_private_replay import fresh_decode, ATMOSPHERE_SHA, PINS as ATM_PINS
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_ifs72_precipitation_partition import load, bounds, ARTIFACT
from alp_radiation_preserve import ARTIFACTS
from alp_h10_ifs72_precipitation_snow import simulate as coupled_simulate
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
    """Independent input checks, shared integration kernel, legacy audit shape."""
    if (len(rad)!=24 or len(precip)!=24 or mode not in MODES or type(dt)!=int or dt not in (300,120)
        or any(len(x)!=2 or not all(finite(y) and 0<=y<=1600 for y in x) for x in rad)
        or any(len(x)!=2 or not all(finite(y) and y>=0 for y in x) for x in precip)):
        raise ValueError("Invalid scenario")
    intervals=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":x[0],"non_snow_mm":x[1]}
               for i,x in enumerate(precip)]
    v=coupled_simulate(rad,atm,intervals,mode="assume_liquid_at_0c",dt=dt,
                       cap=.05,snow_temperature_mode=mode)
    totals=v["totals"]
    if v["complete"] and (abs(totals["natural_mass"]-fsum(x[0] for x in precip))>1e-8 or
                          abs(totals["rain"]-fsum(x[1] for x in precip))>1e-8):
        raise ArithmeticError("Precipitation transfer closure failed")
    if abs(v["mass_residual_kg_m2"])>1e-8 or abs(v["energy_residual_j_m2"])>1e-4:
        raise ArithmeticError("Mass or energy closure failed")
    history=[{"elapsed_h":x["elapsed_seconds"]/3600,"swe_mm":x["swe"],"ice_mm":x["ice"],
              "liquid_mm":x["liquid"],"temperature_c":x["bulk_temp_c"]} for x in v["snapshots"]]
    final=history[-1] if history else {"swe_mm":100.,"temperature_c":-5.}
    return {"dt_seconds":dt,"complete":v["complete"],"termination":v["termination"],
            "elapsed_seconds":v["elapsed_seconds"],"final_swe_mm":final["swe_mm"],
            "final_temperature_c":final["temperature_c"],"history":history,"totals":totals,
            "mass_residual_kg_m2":v["mass_residual_kg_m2"],
            "energy_residual_j_m2":v["energy_residual_j_m2"]}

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
