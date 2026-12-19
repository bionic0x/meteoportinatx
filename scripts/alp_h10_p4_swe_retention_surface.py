"""H10-P4.4: conditional SWE-retention response surface."""
import argparse
import json
from pathlib import Path
import tempfile

from alp_h10_p4_initial_state import MASSES, outcome
from alp_h10_p4_retention_sensitivity import CAPS, DTS, INITIAL
from alp_h10_ifs72_precipitation_snow import simulate, witnesses, MODES
from alp_ifs72_precipitation_partition import load, ARTIFACT, PIN
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import endpoints, verify_atmosphere_zip
from alp_h10_ifs72_thermal_feedback import paired

DRAIN_TOL_MM=1e-8


def axis(values, allowed):
    if not values or len(set(values))!=len(values) or any(v not in allowed for v in values):
        raise ValueError("invalid or duplicate experimental coordinates")
    return sorted(values)


def matched_contrast(forced, control):
    keys=("final_swe_mm","drain_mm","vapor_mm","melt_mm","refreeze_mm")
    result={"delta_"+k+"_vs_control":None for k in keys}
    result["delta_swe_vs_control_mm"]=None
    result["matched_mass_residual_mm"]=None
    if not (forced["complete"] and control["complete"]):
        return result
    for k in keys:
        result["delta_"+k+"_vs_control"]=forced[k]-control[k]
    result["delta_swe_vs_control_mm"]=result["delta_final_swe_mm_vs_control"]
    residual=(result["delta_swe_vs_control_mm"]-forced["natural_mass_mm"]-forced["rain_mm"]
              -result["delta_vapor_mm_vs_control"]+result["delta_drain_mm_vs_control"])
    if abs(residual)>2e-7:
        raise ArithmeticError("matched mass contrast closure failed")
    result["matched_mass_residual_mm"]=residual
    return result


def summarize_cells(trials, masses, caps, modes, per_cell):
    cells=[]
    for swe in masses:
        for cap in caps:
            for mode in modes:
                rows=[x for x in trials if (x["initial_swe_mm"],x["cap"],x["mode"])==(swe,cap,mode)]
                if len(rows)!=per_cell:
                    raise ArithmeticError("cell inventory mismatch")
                valid=[x for x in rows if x["complete"]]
                full=len(valid)==per_cell
                drains=[x["drain_mm"] for x in valid]
                matched=[x["delta_drain_mm_vs_control"] for x in rows
                         if x.get("delta_drain_mm_vs_control") is not None]
                cells.append({"initial_swe_mm":swe,"cap":cap,"mode":mode,
                              "complete":len(valid),"expected":per_cell,
                              "drain_range_mm":[min(drains),max(drains)] if full else None,
                              "matched_complete":len(matched),
                              "delta_drain_vs_control_range_mm":[min(matched),max(matched)]
                                  if len(matched)==per_cell else None,
                              "draining_trials":sum(x>DRAIN_TOL_MM for x in drains) if full else None,
                              "all_no_drain":max(drains)<=DRAIN_TOL_MM if full else None})
    thresholds=[]
    for swe in masses:
        for mode in modes:
            rows=[x for x in cells if x["initial_swe_mm"]==swe and x["mode"]==mode]
            good=[x["cap"] for x in rows if x["all_no_drain"] is True]
            smallest=min(good) if good else None
            all_known=all(x["all_no_drain"] is not None for x in rows)
            # Do not infer a continuous threshold or assume monotonicity.
            thresholds.append({"initial_swe_mm":swe,"mode":mode,
                               "lowest_tested_no_drain_cap":smallest,
                               "all_tested_caps_known":all_known,
                               "higher_tested_cap_with_drain":any(x["cap"]>smallest and x["all_no_drain"] is False
                                   for x in rows) if smallest is not None else None})
    return cells,thresholds


def build(rad,atm,choices,*,masses=MASSES,caps=CAPS,dts=DTS):
    masses,caps,dts=axis(masses,MASSES),axis(caps,CAPS),axis(dts,DTS)
    if len(rad)!=24 or set(atm)!=set(range(0,73,3)) or len(choices)!=9:
        raise ValueError("complete native forcing and nine witnesses required")
    zero=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":0.,"non_snow_mm":0.} for i in range(24)]
    trials,controls=[],[]
    for swe in masses:
        for cap in caps:
            for dt in dts:
                params={**INITIAL,"swe":swe,"cap":cap,"dt":dt}
                key={"initial_swe_mm":swe,"cap":cap,"dt_seconds":dt}
                b=outcome(simulate(rad,atm,zero,mode=MODES[0],**params),zero,MODES[0])
                controls.append({**key,**b})
                for name,w in sorted(choices.items()):
                    for mode in MODES:
                        intervals=w["intervals"]
                        a=outcome(simulate(rad,atm,intervals,mode=mode,**params),intervals,mode)
                        trials.append({**key,"trajectory":name,"mode":mode,**a,
                                       **matched_contrast(a,b)})
    expected=len(masses)*len(caps)*len(dts)*len(choices)*len(MODES)
    keys={(x["initial_swe_mm"],x["cap"],x["dt_seconds"],x["trajectory"],x["mode"]) for x in trials}
    if len(keys)!=expected or len(trials)!=expected or len(controls)!=len(masses)*len(caps)*len(dts):
        raise ArithmeticError("experiment inventory mismatch")
    cells,thresholds=summarize_cells(trials,masses,caps,MODES,len(dts)*len(choices))
    return {"schema":"alp-h10-p4-swe-retention-surface/1","operational":False,"calibrated":False,
            "initial_temperature_c":INITIAL["t0"],"albedo":INITIAL["albedo"],
            "coefficient":INITIAL["coefficient"],"masses_mm":masses,"caps":caps,"dt_seconds":dts,
            "drain_tolerance_mm":DRAIN_TOL_MM,"trials":trials,"controls":controls,
            "cells":cells,"lowest_tested_no_drain":thresholds,
            "expected_trials":expected,"complete_trials":sum(x["complete"] for x in trials),
            "expected_controls":len(controls),"complete_controls":sum(x["complete"] for x in controls),
            "limitations":["One frozen native cell and cycle, homogeneous dry initial state, neutral exchange.",
                           "No-drain means <= numerical tolerance on every completed matched trial; incomplete cells unknown.",
                           "Lowest tested cap is a discrete result, not a continuous threshold or calibration.",
                           "Forced-minus-control drainage is a response contrast, not provenance of drained water.",
                           "No produced snow, observed phase, local SWE or operational change."]}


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
    (out/"swe-retention-surface.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("complete_trials","expected_trials","complete_controls","expected_controls","fresh_fields","lowest_tested_no_drain")}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
