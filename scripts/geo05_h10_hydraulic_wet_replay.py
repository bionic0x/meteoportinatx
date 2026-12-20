#!/usr/bin/env python3
"""Synthetic end-to-end H10 dispatch and GEO-05 wet snowpack replay."""
import argparse
import json
import math
from dataclasses import replace
from pathlib import Path
from alp_resource_constraints import Reservoir,Circuit,Request,dispatch,bounded
from geo05_water_deposition_ledger import adapt
from geo05_wet_produced_input import step,TOTALS
from geo05_grandvalira_liquid_retention import state,CI,LF

AREAS={"A":2000.,"B":1000.}
HOURS=6
STEPS=(300,120)


def simulate(retention,liquid_fraction,cap,dt):
    if (not bounded(retention,0,1) or not bounded(liquid_fraction,0,1) or liquid_fraction>=1
            or not bounded(cap,0,1) or cap>=1 or type(dt)!=int or dt not in STEPS):
        raise ValueError("Invalid scenario")
    reservoir=Reservoir(30.,40.,5.,2.,12.)
    circuits=[Circuit("C",12.,100.,.75,100.)]
    initial_swe=25.
    initial_e=-5*CI*initial_swe
    packs={k:(initial_swe,initial_e) for k in AREAS}
    sums={k:{x:0. for x in TOTALS} for k in AREAS}
    resources={k:0. for k in ("withdrawal_m3","refill_m3","spill_m3","energy_kwh")}
    deposition={k:0. for k in ("supply_kg","deposited_kg","total_loss_kg","deposited_ice_kg","deposited_liquid_kg","deposition_enthalpy_j")}
    history=[]
    for h in range(HOURS):
        cold=h<3
        requests=[Request(k,"C",10. if cold else 0.,0.,5.,retention,i) for i,k in enumerate(AREAS)]
        allocation=dispatch(reservoir,circuits,requests,100.,dt_h=1.)
        definitions={k:{"patch_id":k,"area_m2":area,"produced_temp_c":0.,
                        "produced_liquid_fraction":liquid_fraction,"airborne_loss_fraction_of_supply":None}
                     for k,area in AREAS.items()}
        adapted=adapt(allocation,definitions,1.)
        for k in resources:
            resources[k]+=allocation[k]
        for k in deposition:
            deposition[k]+=adapted["totals"][k]
        reservoir=replace(reservoir,storage_m3=allocation["storage_end_m3"])
        for p in adapted["patches"]:
            k=p["patch_id"]
            m,e=packs[k]
            inp=p["wet_bucket_input"]
            # Constant conditional atmospheric forcing; subdivide interval
            # amounts exactly, not a second application of retention.
            for sec in range(0,3600,dt):
                scale=dt/3600
                m,e,a=step(m,e,-20. if cold else 80.,(-.01 if cold else .01)*scale,
                           (0. if cold else .5)*scale,4.,cap,dt,
                           natural_mass=(.5 if cold else 0.)*scale,natural_temp=-8.,
                           produced_mass=inp["produced_mass"]*scale,
                           produced_temp=inp["produced_temp"],
                           produced_liquid_fraction=inp["produced_liquid_fraction"])
                for key in TOTALS:
                    sums[k][key]+=a[key]
            packs[k]=(m,e)
        history.append({"hour_end":h+1,"storage_m3":reservoir.storage_m3,
                        "withdrawal_m3":allocation["withdrawal_m3"],
                        "energy_kwh":allocation["energy_kwh"],
                        "deposited_kg":adapted["totals"]["deposited_kg"],
                        "patches":{k:{"swe_mm":packs[k][0],"ice_mm":state(*packs[k])[0],
                                      "liquid_mm":state(*packs[k])[1],"temperature_c":state(*packs[k])[2]}
                                   for k in AREAS}})
    pack_totals={key:sum(sums[k][key]*area for k,area in AREAS.items()) for key in TOTALS}
    initial_snow=initial_swe*sum(AREAS.values())
    final_snow=sum(packs[k][0]*area for k,area in AREAS.items())
    final_enthalpy=sum(packs[k][1]*area for k,area in AREAS.items())
    initial_enthalpy=initial_e*sum(AREAS.values())
    p=pack_totals
    snow_mass=final_snow-initial_snow-p["natural_mass"]-p["produced_mass"]-p["vapor"]-p["rain"]+p["drain"]
    snow_energy=final_enthalpy-initial_enthalpy-p["natural_enthalpy"]-p["produced_enthalpy"]-p["heat"]-p["vapor_adv"]-p["rain_enthalpy"]+LF*p["drain"]
    water=30.+resources["refill_m3"]-resources["spill_m3"]-resources["withdrawal_m3"]-reservoir.storage_m3
    conversion=1000*resources["withdrawal_m3"]-deposition["deposited_kg"]-deposition["total_loss_kg"]
    transfer=p["produced_mass"]-deposition["deposited_kg"]
    phase_transfer=p["produced_liquid_input"]-deposition["deposited_liquid_kg"]
    enthalpy_transfer=p["produced_enthalpy"]-deposition["deposition_enthalpy_j"]
    whole=(30000.+initial_snow+1000*resources["refill_m3"]+p["natural_mass"]+p["rain"]+p["vapor"]
           -1000*resources["spill_m3"]-deposition["total_loss_kg"]-p["drain"]-1000*reservoir.storage_m3-final_snow)
    residuals={"reservoir_m3":water,"conversion_kg":conversion,"transfer_kg":transfer,
               "liquid_transfer_kg":phase_transfer,"transfer_enthalpy_j":enthalpy_transfer,
               "snow_mass_kg":snow_mass,"snow_enthalpy_j":snow_energy,"whole_system_kg":whole}
    for key,v in residuals.items():
        limit=1e-2 if key.endswith("_j") else 1e-6
        if not math.isfinite(v) or abs(v)>limit:
            raise ArithmeticError("Closure failed: "+key)
    return {"dt_seconds":dt,"final_reservoir_m3":reservoir.storage_m3,
            "initial_snow_kg":initial_snow,"final_snow_kg":final_snow,
            "resources":resources,"deposition":deposition,"snow_ledger":pack_totals,
            "residuals":residuals,"history":history}


def replay():
    scenarios={}
    for retention in (.5,.7,.9):
        for fraction in (0.,.15,.30):
            for cap in (.02,.05):
                a,b=(simulate(retention,fraction,cap,d) for d in STEPS)
                scenarios[f"retention={retention:g};f={fraction:g};cap={cap:g}"]={"300s":a,"120s":b,
                    "final_snow_difference_kg":abs(a["final_snow_kg"]-b["final_snow_kg"])}
    maxima={k:max(abs(v[s]["residuals"][k]) for v in scenarios.values() for s in ("300s","120s"))
            for k in next(iter(scenarios.values()))["120s"]["residuals"]}
    return {"schema":"geo05-h10-hydraulic-wet-replay/1","operational":False,"calibrated":False,
            "forcing":"SYNTHETIC","actual_production":None,"actual_snow_state":None,"actual_runoff":None,
            "scenarios":scenarios,"max_residuals":maxima,
            "max_final_snow_step_difference_kg":max(v["final_snow_difference_kg"] for v in scenarios.values()),
            "limitations":["Six-hour prescribed schedule and forcing, hypothetical reservoir, circuit, area and coefficients.",
                           "Dispatch is greedy and conditional; no wet-bulb, target controller or physical machine curve claim.",
                           "Existing deposited-mass retention applied once; loss attribution unknown.",
                           "Natural and produced input ledger, homogeneous pack, no source-specific retained mass.",
                           "Electricity accounting is separate from snow enthalpy; no conversion of all pumping energy into snow heat.",
                           "No density, compaction, geometry, observed initialization, ground startup or ice depletion extension."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    ref=d["scenarios"]["retention=0.7;f=0.15;cap=0.05"]["120s"]
    print(json.dumps({"max_residuals":d["max_residuals"],"step_difference_kg":d["max_final_snow_step_difference_kg"],
                      "reference":{k:ref[k] for k in ("resources","deposition","final_snow_kg","final_reservoir_m3","snow_ledger","history")}}))
