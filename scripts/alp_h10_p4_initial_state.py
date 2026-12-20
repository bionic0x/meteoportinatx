"""H10-P4.2: distinguish initial SWE from initial cold content."""
import argparse
import json
from pathlib import Path
import tempfile

from alp_h10_p4_retention_sensitivity import summarize, DTS, INITIAL
from alp_h10_ifs72_precipitation_snow import simulate, witnesses, MODES
from alp_ifs72_precipitation_partition import load, ARTIFACT, PIN
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import endpoints, verify_atmosphere_zip
from alp_h10_ifs72_thermal_feedback import paired
from alp_surface_energy import finite
from geo05_grandvalira_liquid_retention import CI

MASSES = (25., 50., 100., 200., 400.)
CAP = .02


def initial_states(masses=MASSES):
    if not masses or len(set(masses))!=len(masses) or any(m not in MASSES for m in masses):
        raise ValueError("invalid initial mass axis")
    result=[]
    for m in masses:
        for mode,t in (("fixed_temperature",-5.),("fixed_cold_content",-500./m)):
            if m==100. and mode=="fixed_cold_content":
                continue  # identical physical reference; do not count twice
            result.append({"initial_swe_mm":m,"initial_temp_c":t,"initial_cold_content_j_m2":-m*CI*t,
                           "initialization":mode if m!=100. else "shared_reference"})
    return result


def outcome(result, intervals, mode):
    if result["complete"]:
        return {"complete":True,"termination":result["termination"],"elapsed_seconds":result["elapsed_seconds"],
                **summarize(result,intervals,mode)}
    # Preserve the unsupported horizon; never compare a partial endpoint with 72h.
    elapsed=result["elapsed_seconds"]
    if not finite(elapsed) or not 0<=elapsed<72*3600:
        raise ArithmeticError("invalid partial temporal support")
    mass=abs(result["mass_residual_kg_m2"])
    energy=abs(result["energy_residual_j_m2"])
    if not all(finite(v) for v in (mass,energy)) or mass>1e-7 or energy>1e-4:
        raise ArithmeticError("partial conservation failure")
    return {"complete":False,"termination":result["termination"],"elapsed_seconds":elapsed,
            "final_swe_mm":None,"final_temp_c":None,"drain_mm":None,"refreeze_mm":None,"melt_mm":None,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def build(rad,atm,choices,*,masses=MASSES,dts=DTS):
    if len(rad)!=24 or set(atm)!=set(range(0,73,3)) or len(choices)!=9:
        raise ValueError("complete forcing and nine witnesses required")
    if not dts or len(set(dts))!=len(dts) or any(d not in DTS for d in dts):
        raise ValueError("invalid timestep axis")
    states=initial_states(masses)
    zero=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":0.,"non_snow_mm":0.} for i in range(24)]
    trials,controls=[],[]
    for s in states:
        for dt in dts:
            params=dict(swe=s["initial_swe_mm"],t0=s["initial_temp_c"],albedo=INITIAL["albedo"],
                        coefficient=INITIAL["coefficient"],cap=CAP,dt=dt)
            b=outcome(simulate(rad,atm,zero,mode=MODES[0],**params),zero,MODES[0])
            controls.append({**s,"dt_seconds":dt,**b})
            for name,w in sorted(choices.items()):
                for mode in MODES:
                    intervals=w["intervals"]
                    a=outcome(simulate(rad,atm,intervals,mode=mode,**params),intervals,mode)
                    trials.append({**s,"dt_seconds":dt,"trajectory":name,"mode":mode,**a,
                                   "delta_swe_vs_control_mm":a["final_swe_mm"]-b["final_swe_mm"]
                                   if a["complete"] and b["complete"] else None})
    expected=len(states)*len(dts)*len(choices)*len(MODES)
    keys={(x["initial_swe_mm"],x["initialization"],x["dt_seconds"],x["trajectory"],x["mode"]) for x in trials}
    if len(trials)!=expected or len(keys)!=expected or len(controls)!=len(states)*len(dts):
        raise ArithmeticError("experiment inventory mismatch")
    lookup={(x["initial_swe_mm"],x["initialization"],x["dt_seconds"],x["trajectory"],x["mode"]):x for x in trials}
    contrasts=[]
    for a in trials:
        if a["initialization"]!="fixed_cold_content":
            continue
        b=lookup[(a["initial_swe_mm"],"fixed_temperature",a["dt_seconds"],a["trajectory"],a["mode"])]
        contrasts.append({k:a[k] for k in ("initial_swe_mm","dt_seconds","trajectory","mode")} |
                         {k:a[k]-b[k] if a["complete"] and b["complete"] else None
                          for k in ("final_swe_mm","drain_mm","refreeze_mm","melt_mm")})
    return {"schema":"alp-h10-p4-initial-state-sensitivity/1","operational":False,"calibrated":False,
            "cap":CAP,"albedo":INITIAL["albedo"],"coefficient":INITIAL["coefficient"],"states":states,
            "trials":trials,"controls":controls,"fixed_cold_minus_fixed_temperature":contrasts,
            "complete_trials":sum(x["complete"] for x in trials),"complete_controls":sum(x["complete"] for x in controls),
            "expected_trials":expected,"expected_controls":len(states)*len(dts),
            "limitations":["One frozen native cell/cycle, dry initial snow, hypothetical SWE and temperature.",
                           "Fixed cold content is a matched-energy contrast, not an observed thermal profile.",
                           "Partial domain rejection is not observed complete melt; 72h outputs remain null.",
                           "Retention fixed at 2%, phase conditional; no local calibration or operational use."]}


def run(store,out):
    if ARTIFACTS[ARTIFACT]!=PIN:
        raise ValueError("precipitation pin mismatch")
    pins={**PINS,"precipitation":ARTIFACT}
    with tempfile.TemporaryDirectory() as d:
        paths={k:Path(d)/(k+".zip") for k in pins}
        restores=[restore_zip(store,aid,paths[k]) for k,aid in pins.items()]
        raw=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
        count=fresh_decode(paths["atmosphere"],raw)
        if count!=125 or any(r.get("readback_verified") is not True for r in restores):
            raise ValueError("incomplete private verification")
        rad=Path(d)/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad,paths["selective"])
        result=build(paired(json.loads(rad.read_bytes())),endpoints(json.loads(raw)),witnesses(load(paths["precipitation"])))
        result.update(cycle_utc="2026-12-18T06:00:00Z",native_cell=[42.5,2.],restored_archives=restores,
                      fresh_fields={"atmosphere":count,"radiation":48,"precipitation":50})
    out.mkdir(parents=True,exist_ok=True)
    (out/"initial-state-sensitivity.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("complete_trials","expected_trials","complete_controls","expected_controls","fresh_fields")}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
