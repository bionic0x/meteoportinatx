"""DUST-04a: paired prescribed-albedo response, NOT a dust optical law."""
import argparse
import json
from math import fsum
from pathlib import Path
import tempfile

from alp_h10_ifs72_precipitation_snow import simulate, witnesses, MODES
from alp_h10_p4_retention_sensitivity import summarize
from alp_ifs72_precipitation_partition import load, ARTIFACT, PIN
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import endpoints, verify_atmosphere_zip
from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_surface_energy import finite

ALBEDOS=(.8,.7,.6,.5)
CAPS=(.02,.05)
DTS=(120,300)
INITIAL=dict(swe=100.,t0=-5.,coefficient=.002)
REFERENCE=.8


def build(rad,atm,choices,*,albedos=ALBEDOS,caps=CAPS,dts=DTS):
    if len(rad)!=24 or set(atm)!=set(range(0,73,3)) or len(choices)!=9:
        raise ValueError("complete native 72h forcing and nine witnesses required")
    for axis,allowed in ((albedos,ALBEDOS),(caps,CAPS),(dts,DTS)):
        if not axis or len(set(axis))!=len(axis) or any(x not in allowed for x in axis):
            raise ValueError("invalid experiment axis")
    if REFERENCE not in albedos or any(not finite(sw) or sw<0 or not finite(lw) or lw<0 for sw,lw in rad):
        raise ValueError("reference and valid radiation required")
    incident=fsum(sw*DURATION for sw,_ in rad)
    trials=[]
    for name,w in sorted(choices.items()):
        intervals=w["intervals"]
        for mode in MODES:
            for cap in caps:
                for dt in dts:
                    # Reuse reference result for paired comparisons, never duplicate controls.
                    base=summarize(simulate(rad,atm,intervals,mode=mode,dt=dt,
                                            cap=cap,albedo=REFERENCE,**INITIAL),intervals,mode)
                    for a in albedos:
                        stats=base if a==REFERENCE else summarize(simulate(
                            rad,atm,intervals,mode=mode,dt=dt,cap=cap,albedo=a,**INITIAL),intervals,mode)
                        contrast={k:stats[k]-base[k] for k in
                                  ("final_swe_mm","melt_mm","refreeze_mm","drain_mm","vapor_mm")}
                        residual=contrast["final_swe_mm"]-contrast["vapor_mm"]+contrast["drain_mm"]
                        if abs(residual)>2e-7:
                            raise ArithmeticError("matched mass contrast fails")
                        trials.append(dict(trajectory=name,mode=mode,cap=cap,dt_seconds=dt,
                                           albedo=a,reference=a==REFERENCE,**stats,
                                           extra_absorbed_shortwave_j_m2=(REFERENCE-a)*incident,
                                           mass_contrast_residual_mm=residual,
                                           delta_vs_matched_reference=contrast))
    expected=9*len(MODES)*len(caps)*len(dts)*len(albedos)
    keys={(v["trajectory"],v["mode"],v["cap"],v["dt_seconds"],v["albedo"]) for v in trials}
    refs=sum(v["reference"] for v in trials)
    if len(trials)!=expected or len(keys)!=expected or refs!=expected//len(albedos):
        raise ArithmeticError("incomplete or duplicated optical matrix")
    return {"schema":"alp-h10-dust-albedo-sensitivity/1","operational":False,"calibrated":False,
            "actual_dust_mass_mg_m2":None,"observed_albedo":None,"optical_law":None,
            "initial":INITIAL,"reference_albedo":REFERENCE,"albedos":list(albedos),
            "caps":list(caps),"dt_seconds":list(dts),"incident_shortwave_j_m2":incident,
            "complete_trials":len(trials),"reference_trials":refs,"perturbed_trials":len(trials)-refs,
            "trials":trials,
            "limitations":["Albedos prescribed and constant for 72h, not dust-derived or calibrated.",
                           "Atmospheric shortwave forcing identical: no extra aerosol attenuation term.",
                           "Same hypothetical initial snowpack, native cell and cycle; no local observed dust.",
                           "No production, renewal/burial of surface dust, layer optics or actual melt claim.",
                           "Matched SWE contrast is net vapor minus drainage, not melt alone."]}


def run(store,out):
    if ARTIFACTS[ARTIFACT]!=PIN:
        raise ValueError("precipitation pin mismatch")
    pins={**PINS,"precipitation":ARTIFACT}
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        paths={k:root/(k+".zip") for k in pins}
        restores=[restore_zip(store,aid,paths[k]) for k,aid in pins.items()]
        raw=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
        count=fresh_decode(paths["atmosphere"],raw)
        if count!=125:
            raise ValueError("incomplete atmosphere decode")
        rad=root/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad,paths["selective"])
        result=build(paired(json.loads(rad.read_bytes())),endpoints(json.loads(raw)),
                     witnesses(load(paths["precipitation"])))
        result.update(cycle_utc="2026-12-18T06:00:00Z",native_cell=[42.5,2.],
                      restored_archives=restores,fresh_fields={"atmosphere":count,"radiation":48,"precipitation":50})
    out.mkdir(parents=True,exist_ok=True)
    (out/"dust-albedo.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("complete_trials","reference_trials","perturbed_trials","fresh_fields")}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
