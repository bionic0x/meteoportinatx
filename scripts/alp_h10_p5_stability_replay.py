"""Matched stable-exchange sensitivity on frozen IFS72; no operational forecast."""
import argparse
import json
from pathlib import Path
import tempfile

from alp_h10_ifs72_precipitation_snow import simulate, witnesses
from alp_h10_p4_retention_sensitivity import summarize, INITIAL
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_ifs72_precipitation_partition import ARTIFACT, PIN, load
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import endpoints, verify_atmosphere_zip
from alp_h10_ifs72_thermal_feedback import paired

CAPS=(.02,.05)
DTS=(300,120)
POLICIES=tuple({"ri_cap":r,"wind_floor":w,"z0":.001} for r in (.05,.2) for w in (0.,.5))
MODE="assume_liquid_at_0c"


def build(rad,atm,choices):
    if len(rad)!=24 or set(atm)!=set(range(0,73,3)) or len(choices)!=9:
        raise ValueError("complete native support and nine witnesses required")
    controls=[]
    trials=[]
    for name,w in sorted(choices.items()):
        intervals=w["intervals"]
        for cap in CAPS:
            for dt in DTS:
                key={"trajectory":name,"cap":cap,"dt_seconds":dt}
                neutral=simulate(rad,atm,intervals,mode=MODE,dt=dt,cap=cap,**INITIAL)
                base=summarize(neutral,intervals,MODE)
                controls.append({**key,**base})
                for policy in POLICIES:
                    result=simulate(rad,atm,intervals,mode=MODE,dt=dt,cap=cap,
                                    stability=policy,**INITIAL)
                    row={**key,"policy":dict(policy),"complete":result["complete"],
                         "elapsed_seconds":result["elapsed_seconds"],"termination":result["termination"],
                         "stability":result["stability"],
                         "mass_residual_kg_m2":result["mass_residual_kg_m2"],
                         "energy_residual_j_m2":result["energy_residual_j_m2"],
                         "snow_transfer_residual_mm":result["snow_transfer_residual_mm"],
                         "non_snow_transfer_residual_mm":result["non_snow_transfer_residual_mm"]}
                    if result["complete"]:
                        stats=summarize(result,intervals,MODE)
                        row["final"]=stats
                        row["delta_vs_neutral"]={k:stats[k]-base[k] for k in
                            ("final_swe_mm","final_temp_c","drain_mm","melt_mm","refreeze_mm","vapor_mm")}
                    else:
                        row["partial"]={"totals":result["totals"],"snapshots":result["snapshots"]}
                        row["final"]=None
                        row["delta_vs_neutral"]=None
                    trials.append(row)
    keys={(r["trajectory"],r["cap"],r["dt_seconds"],r["policy"]["ri_cap"],
           r["policy"]["wind_floor"]) for r in trials}
    if len(trials)!=144 or len(keys)!=144 or len(controls)!=36:
        raise ArithmeticError("incomplete or duplicated stability matrix")
    complete=sum(r["complete"] is True for r in trials)
    return {"schema":"alp-h10-p5-stability-replay/1","operational":False,"calibrated":False,
            "initial":INITIAL,"phase_hypothesis":MODE,"policies":POLICIES,
            "trials":trials,"neutral_controls":controls,
            "complete_trials":complete,"complete_controls":len(controls),
            "acceptance":"PASS" if complete==144 else "INCOMPLETE",
            "limitations":["One cell, one frozen cycle, hypothetical initial pack and liquid phase.",
                           "Capped thermal Ri and effective wind floor are sensitivity hypotheses.",
                           "No unstable extrapolation, no silent neutral fallback; partial cases not compared at 72h.",
                           "Homogeneous wet bucket, fixed albedo, no observed roughness or calibration.",
                           "No produced snow in this matrix; existing optional production path remains unchanged."]}


def run(store,out):
    if ARTIFACTS[ARTIFACT]!=PIN:
        raise ValueError("precipitation pin mismatch")
    pins={**PINS,"precipitation":ARTIFACT}
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        paths={k:root/(k+".zip") for k in pins}
        restores=[restore_zip(store,aid,paths[k]) for k,aid in pins.items()]
        if any(r.get("readback_verified") is not True for r in restores):
            raise ValueError("unverified restore")
        for r in restores:
            print(json.dumps(r))
        atm=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
        count=fresh_decode(paths["atmosphere"],atm)
        if count!=125:
            raise ValueError("incomplete atmosphere")
        rad=root/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad,paths["selective"])
        result=build(paired(json.loads(rad.read_bytes())),endpoints(json.loads(atm)),
                     witnesses(load(paths["precipitation"])))
        result.update(cycle_utc="2026-12-18T06:00:00Z",native_cell=[42.5,2.],
                      restored_archives=restores,
                      fresh_fields={"atmosphere":count,"radiation":48,"precipitation":50})
    out.mkdir(parents=True,exist_ok=True)
    (out/"stability-replay.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("complete_trials","complete_controls","acceptance","fresh_fields")}))
    if result["acceptance"]!="PASS":
        raise ArithmeticError("incomplete stability sensitivity; see preserved diagnostic receipt")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
