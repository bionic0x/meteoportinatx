"""Frozen-cycle jointly feasible precipitation sensitivity, not an operational forecast."""
import argparse
import json
from pathlib import Path
import tempfile

from alp_ifs72_precipitation_partition import bounds, load, ARTIFACT, PIN
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import endpoints, interpolate, verify_atmosphere_zip, digest
from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_surface_energy import finite, SIGMA
from geo05_grandvalira_liquid_retention import state, advance, CI, LF
from geo05_wet_produced_input import deposit, TOTALS
from geo05_grandvalira_turbulent_interval import turbulent
from alp_h10_ifs72_wet_replay import simulate as baseline

MODES=("omit_non_snow","assume_liquid_at_0c")


def witnesses(rows):
    # One authoritative LP implementation, including its independent cumulative checks.
    result = bounds(rows)
    choices = {w["name"]: w for w in result["joint_witnesses"]}
    if len(choices) != 9:
        raise ValueError("nine distinct joint trajectory labels required")
    return choices


def simulate(rad,atm,intervals,*,mode,dt,swe=100.,t0=-5.,albedo=.8,cap=.02,coefficient=.002,
             snow_temperature_mode="AIR_CAPPED"):
    if (snow_temperature_mode not in ("AIR_CAPPED", "ZERO_C") or type(dt) is not int
            or len(rad)!=24 or len(intervals)!=24 or mode not in MODES or dt not in (300,120)
            or not all(finite(v) for v in (swe,t0,albedo,cap,coefficient)) or swe<=0
            or not -50<=t0<=0 or not 0<=albedo<=1 or not 0<=cap<1 or not 0<=coefficient<=.02):
        raise ValueError("invalid scenario")
    for i,r in enumerate(intervals):
        if (r["start_h"]!=3*i or r["end_h"]!=3*(i+1)
                or any(not finite(r[k]) or r[k]<0 for k in ("snow_mm","non_snow_mm"))):
            raise ValueError("invalid precipitation interval")
    m=swe
    e0=e=swe*CI*t0
    totals={k:0. for k in TOTALS}
    omitted=0.
    elapsed=0
    snapshots=[]
    reason="COMPLETE"
    for i,(sw,lw) in enumerate(rad):
        a,b=atm.get(3*i),atm.get(3*(i+1))
        if a is None or b is None:
            reason="MISSING_ADJACENT_ENDPOINT"
            break
        row=intervals[i]
        for offset in range(0,DURATION,dt):
            forcing=interpolate(a,b,(offset+dt/2)/DURATION)
            solid=row["snow_mm"]*dt/DURATION
            other=row["non_snow_mm"]*dt/DURATION
            rain=other if mode=="assume_liquid_at_0c" else 0.
            try:
                mn,en,d=deposit(m,e,natural_mass=solid,natural_temp=(min(0.,forcing["air_c"]) if snow_temperature_mode == "AIR_CAPPED" else 0.),
                                produced_mass=0.,produced_temp=0.,produced_liquid_fraction=0.)
                _,_,ts=state(mn,en)
                h,_,mdot=turbulent(forcing["air_c"],forcing["dewpoint_c"],forcing["pressure_hpa"],
                                    forcing["wind_ms"],ts,coefficient)
                q=(1-albedo)*sw+.99*(lw-SIGMA*(ts+273.15)**4)+h
                mn,en,ledger=advance(mn,en,q,mdot*dt,rain,0.,cap,dt)
            except ValueError:
                reason="BUCKET_DOMAIN_REJECTED"
                break
            ledger.update(d)
            ledger["refreeze"]+=d["mix_refreeze"]
            m,e=mn,en
            for k in TOTALS:
                totals[k]+=ledger[k]
            omitted+=other-rain
            elapsed+=dt
        ice,liq,t=state(m,e)
        snapshots.append({"elapsed_seconds":elapsed,"swe":m,"ice":ice,"liquid":liq,"bulk_temp_c":t})
        if reason!="COMPLETE":
            break
    mass=m-swe-totals["natural_mass"]-totals["vapor"]-totals["rain"]+totals["drain"]
    energy=e-e0-totals["natural_enthalpy"]-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]
    if abs(mass)>1e-7 or abs(energy)>1e-4:
        raise ArithmeticError("precipitation replay closure failed")
    return {"complete":reason=="COMPLETE" and elapsed==24*DURATION,
            "elapsed_seconds":elapsed,"termination":reason,"dt_seconds":dt,"mode":mode,
            "omitted_non_snow_mm":omitted,"totals":totals,"snapshots":snapshots,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def build(rad_raw,atm_raw,rows):
    rad=paired(json.loads(rad_raw))
    atm=endpoints(json.loads(atm_raw))
    if len(rows)!=25 or len(atm)!=25:
        raise ValueError("complete native forcing required")
    choices=witnesses(rows)
    runs=[]
    for name,v in choices.items():
        for mode in MODES:
            for dt in (300,120):
                runs.append({"trajectory":name,**simulate(rad,atm,v["intervals"],mode=mode,dt=dt)})
    zero=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":0.,"non_snow_mm":0.} for i in range(24)]
    controls=[simulate(rad,atm,zero,mode=MODES[0],dt=dt) for dt in (300,120)]
    checks=[]
    for control in controls:
        ref=baseline(rad,atm,swe=100.,t0=-5.,albedo=.8,cap=.02,coefficient=.002,dt=control["dt_seconds"])
        if control["elapsed_seconds"]!=ref["elapsed_seconds"] or len(control["snapshots"])!=len(ref["snapshots"]):
            raise ArithmeticError("zero-precipitation temporal support differs")
        ds=max(abs(a["swe"]-b["swe"]) for a,b in zip(control["snapshots"],ref["snapshots"]))
        dtc=max(abs(a["bulk_temp_c"]-b["bulk_temp_c"]) for a,b in zip(control["snapshots"],ref["snapshots"]))
        if max(ds,dtc)>1e-9:
            raise ArithmeticError("zero-precipitation control differs from established wet replay")
        checks.append({"dt_seconds":control["dt_seconds"],"max_swe_difference_mm":ds,"max_bulk_temperature_difference_c":dtc})
    return {"schema":"alp-h10-ifs72-precipitation-snow-replay/1","operational":False,
            "calibrated":False,"cycle_utc":"2026-12-18T06:00:00Z","native_cell":[42.5,2.],
            "radiation_receipt_sha256":digest(rad_raw),"atmosphere_receipt_sha256":digest(atm_raw),
            "precipitation_archive_sha256":PIN[2],"source_rows":rows,"trajectories":choices,
            "initial_swe":100.,"initial_temp_c":-5.,"albedo":.8,"cap":.02,"coefficient":.002,
            "runs":runs,"zero_precipitation_controls":controls,"baseline_equivalence":checks,
            "limitations":["LP witnesses conditional on packingError; nonunique optima, no probability or certified error bounds.",
                           "Uniform deposition within native three-hour intervals, solid temperature min(air,0) by hypothesis.",
                           "Non-snow omitted or assumed entirely liquid at 0 C, not verified rain or exhaustive phase scenarios.",
                           "Homogeneous shared retention bucket, bulk equals skin, neutral transfer, no ground heat or observed initialization."]}


def run(store,out):
    if ARTIFACTS[ARTIFACT]!=PIN:
        raise ValueError("precipitation pin differs")
    pins={**PINS,"precipitation":ARTIFACT}
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        paths={k:root/(k+".zip") for k in pins}
        restores=[restore_zip(store,aid,paths[k]) for k,aid in pins.items()]
        for r in restores:
            print(json.dumps(r))
        atm=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
        count=fresh_decode(paths["atmosphere"],atm)
        rad=root/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad,paths["selective"])
        result=build(rad.read_bytes(),atm,load(paths["precipitation"]))
        result.update(restored_archives=restores,fresh_atmosphere_fields=count,
                      fresh_radiation_fields=48,fresh_precipitation_fields=50)
    out.mkdir(parents=True,exist_ok=True)
    (out/"precipitation-snow-replay.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    runs=result["runs"]
    print(json.dumps({"fresh_fields":223,"trajectories":len(result["trajectories"]),
                      "complete_trials":sum(r["complete"] for r in runs),"trials":len(runs),
                      "max_mass_residual":max(abs(r["mass_residual_kg_m2"]) for r in runs),
                      "max_energy_residual":max(abs(r["energy_residual_j_m2"]) for r in runs)}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
