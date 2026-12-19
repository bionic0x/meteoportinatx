"""H10-P4: controlled retention sensitivity, never operational forcing."""
import argparse
import json
from math import fsum
from pathlib import Path
import tempfile

from alp_h10_ifs72_precipitation_snow import simulate, witnesses, MODES
from alp_ifs72_precipitation_partition import load, ARTIFACT, PIN
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import endpoints, verify_atmosphere_zip
from alp_h10_ifs72_thermal_feedback import paired
from alp_surface_energy import finite

CAPS = (.01, .02, .03, .05, .08)
DTS = (300, 120)
INITIAL = dict(swe=100., t0=-5., albedo=.8, coefficient=.002)
MASS_KEYS = ("melt", "refreeze", "drain", "vapor", "natural_mass", "rain")


def summarize(result, intervals, mode):
    if not result["complete"] or result["elapsed_seconds"] != 72*3600:
        raise ArithmeticError("incomplete H10-P4 trial: "+result["termination"])
    if len(result["snapshots"]) != 24:
        raise ArithmeticError("unexpected temporal support")
    if any(s["elapsed_seconds"] != (i+1)*10800 for i,s in enumerate(result["snapshots"])):
        raise ArithmeticError("unexpected snapshot time")
    totals = result["totals"]
    snow = fsum(x["snow_mm"] for x in intervals)
    other = fsum(x["non_snow_mm"] for x in intervals)
    rain = other if mode == "assume_liquid_at_0c" else 0.
    if max(abs(totals["natural_mass"]-snow), abs(totals["rain"]-rain),
           abs(result["omitted_non_snow_mm"]-(other-rain))) > 1e-8:
        raise ArithmeticError("precipitation transfer mismatch")
    mass = abs(result["mass_residual_kg_m2"])
    energy = abs(result["energy_residual_j_m2"])
    final = result["snapshots"][-1]
    out = {"final_swe_mm":final["swe"], "final_ice_mm":final["ice"],
           "final_liquid_mm":final["liquid"], "final_temp_c":final["bulk_temp_c"],
           "peak_sampled_liquid_mm":max(s["liquid"] for s in result["snapshots"]),
           "omitted_non_snow_mm":result["omitted_non_snow_mm"],
           "mass_residual_kg_m2":mass, "energy_residual_j_m2":energy}
    out.update({k+"_mm":totals[k] for k in MASS_KEYS})
    if not all(finite(v) for v in out.values()) or mass > 1e-7 or energy > 1e-4:
        raise ArithmeticError("nonfinite or unclosed trial")
    return out


def build(rad, atm, choices, *, caps=CAPS, dts=DTS):
    if len(rad)!=24 or set(atm)!=set(range(0,73,3)) or len(choices)!=9:
        raise ValueError("complete native 72h forcing and nine witnesses required")
    if (not caps or len(set(caps))!=len(caps) or any(c not in CAPS for c in caps)
        or not dts or len(set(dts))!=len(dts) or any(d not in DTS for d in dts)):
        raise ValueError("invalid or duplicate experimental coordinates")
    zero = [{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":0.,"non_snow_mm":0.} for i in range(24)]
    trials, controls = [], []
    for cap in caps:
        for dt in dts:
            mode = "omit_non_snow"
            base = summarize(simulate(rad,atm,zero,mode=mode,dt=dt,cap=cap,**INITIAL),zero,mode)
            controls.append({"cap":cap,"dt_seconds":dt,**base})
            for name,w in sorted(choices.items()):
                for mode in MODES:
                    intervals = w["intervals"]
                    stats = summarize(simulate(rad,atm,intervals,mode=mode,dt=dt,cap=cap,**INITIAL),intervals,mode)
                    trials.append({"cap":cap,"dt_seconds":dt,"trajectory":name,"mode":mode,**stats,
                                   "delta_swe_vs_matched_control_mm":stats["final_swe_mm"]-base["final_swe_mm"]})
    expected = len(caps)*len(dts)*len(choices)*len(MODES)
    keys = {(x["cap"],x["dt_seconds"],x["trajectory"],x["mode"]) for x in trials}
    if len(trials)!=expected or len(keys)!=expected or len(controls)!=len(caps)*len(dts):
        raise ArithmeticError("incomplete or duplicate experiment")
    # Compare identical witness, phase and timestep against the 2% reference.
    lookup = {(x["cap"],x["dt_seconds"],x["trajectory"],x["mode"]):x for x in trials}
    contrasts = []
    if .02 in caps:
        for x in trials:
            ref = lookup[(.02,x["dt_seconds"],x["trajectory"],x["mode"])]
            contrasts.append({k:x[k] for k in ("cap","dt_seconds","trajectory","mode")} |
                             {k:x[k]-ref[k] for k in ("final_swe_mm","drain_mm","refreeze_mm","melt_mm")})
    return {"schema":"alp-h10-p4-retention-sensitivity/1","operational":False,"calibrated":False,
            "initial":INITIAL,"caps":list(caps),"dt_seconds":list(dts),"trials":trials,"controls":controls,
            "contrasts_vs_cap_0_02":contrasts,"complete_trials":len(trials),"complete_controls":len(controls),
            "limitations":["One frozen native cell and cycle, homogeneous bucket and hypothetical initial state.",
                           "Non-snow omitted or assumed liquid at 0 C, not observed phase.",
                           "Retention fractions are experimental, not calibrated; no probabilities or response envelope.",
                           "Peak liquid sampled at three-hour endpoints, not continuous maximum."]}


def run(store,out):
    if ARTIFACTS[ARTIFACT]!=PIN:
        raise ValueError("precipitation archive pin mismatch")
    pins={**PINS,"precipitation":ARTIFACT}
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        paths={k:root/(k+".zip") for k in pins}
        restores=[restore_zip(store,aid,paths[k]) for k,aid in pins.items()]
        atm_raw=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
        count=fresh_decode(paths["atmosphere"],atm_raw)
        if count!=125:
            raise ValueError("incomplete fresh atmospheric decode")
        rad_file=root/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad_file,paths["selective"])
        result=build(paired(json.loads(rad_file.read_bytes())),endpoints(json.loads(atm_raw)),
                     witnesses(load(paths["precipitation"])))
        result.update(cycle_utc="2026-12-18T06:00:00Z",native_cell=[42.5,2.],
                      restored_archives=restores,fresh_fields={"atmosphere":count,"radiation":48,"precipitation":50})
    out.mkdir(parents=True,exist_ok=True)
    (out/"retention-sensitivity.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("complete_trials","complete_controls","fresh_fields")}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
