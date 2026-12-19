"""Conditional 72h IFS radiation sensitivity with evolving bulk/skin temperature."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from alp_surface_energy import Pack, step, CI, finite

ARCHIVES = ["ece8b8c409242b36885d6e70a32a300311d5994c63017e4ba447a350d03bd40b",
            "a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be",
            "1ed7770d43c9cc973c622d67da3a65d05f9eacfaf8f267c81fefc00a0593b95f"]
DURATION = 10800
SCENARIOS = (("temperate", 0., .65), ("cold", -5., .8))
STEPS = (300, 120)


def paired(receipt):
    if (receipt.get("schema")!="alp-ifs72-frozen-recovery/1"
            or receipt.get("cycle_utc")!="2026-12-18T06:00:00Z"
            or receipt.get("source_archives")!=ARCHIVES
            or receipt.get("valid_field_intervals")!=48 or receipt.get("complete_intervals")!=24):
        raise ValueError("complete frozen IFS72 recovery required")
    result={}
    for row in receipt["intervals"]:
        lead, field = row["end_lead_h"],row["field"]
        value=row["mean_w_m2"]
        if (type(lead) is not int or lead not in range(3,73,3)
                or row["start_lead_h"]!=lead-3 or row["hourly_mean"] is not False
                or field not in ("strd","ssrd") or not finite(value) or not 0<=value<=1600
                or (lead,field) in result):
            raise ValueError("invalid native radiation interval")
        result[lead,field]=value
    if set(result)!={(h,f) for h in range(3,73,3) for f in ("strd","ssrd")}:
        raise ValueError("incomplete or duplicate intervals")
    return [(result[h,"ssrd"], result[h,"strd"]) for h in range(3,73,3)]


def simulate(fluxes, *, t0, albedo, dt, feedback, swe=100.):
    if (type(dt) is not int or dt<=0 or DURATION%dt
            or not finite(swe) or swe<=0 or not finite(t0) or not -50<=t0<=0
            or not finite(albedo) or not 0<=albedo<=1 or type(feedback) is not bool):
        raise ValueError("invalid sensitivity scenario")
    state=Pack(swe,0.,-swe*CI*t0)
    initial_cold=state.cold
    total=dict(net_j_m2=0.,melt_kg_m2=0.,refreeze_kg_m2=0.,runoff_kg_m2=0.,unallocated_j_m2=0.)
    snapshots=[]
    for i,(sw,lw) in enumerate(fluxes,1):
        for _ in range(DURATION//dt):
            if state.ice<=0:
                raise ValueError("bare ground outside model")
            bulk=-state.cold/(state.ice*CI)
            if bulk < -50:
                raise ValueError("bulk temperature outside sensitivity domain")
            ts=bulk if feedback else t0
            state,ledger=step(state,sw=sw,lw=lw,surface_c=ts,albedo=albedo,
                              sensible=0.,latent=0.,ground=0.,rain_heat=0.,
                              vapor_kg=0.,dt=dt)
            for k in total:
                total[k]+=ledger[k]
        if state.ice<=0:
            raise ValueError("bare ground outside model")
        final_t=-state.cold/(state.ice*CI)
        if final_t < -50:
            raise ValueError("bulk temperature outside sensitivity domain")
        snapshots.append({"lead_h":3*i,"bulk_temp_c":final_t,"ice":state.ice,
                          "liquid":state.liquid,"cold_j_m2":state.cold})
    mass=swe-state.ice-state.liquid-total["runoff_kg_m2"]
    energy=total["net_j_m2"]-(initial_cold-state.cold+
              (total["melt_kg_m2"]-total["refreeze_kg_m2"])*334000+
              total["unallocated_j_m2"])
    if abs(mass)>1e-7 or abs(energy)>1e-4:
        raise ArithmeticError("integrated ledger closure failed")
    return {"dt_seconds":dt,"feedback":feedback,"totals":total,"snapshots":snapshots,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def build(raw):
    receipt=json.loads(raw)
    fluxes=paired(receipt)
    results={}
    for name,t0,a in SCENARIOS:
        runs=[simulate(fluxes,t0=t0,albedo=a,dt=d,feedback=True) for d in STEPS]
        fixed=simulate(fluxes,t0=t0,albedo=a,dt=STEPS[0],feedback=False)
        results[name]={"t0_c":t0,"albedo":a,"swe_initial_mm":100,
                       "feedback":runs,"fixed_surface":fixed,
                       "final_temperature_step_difference_c":abs(runs[0]["snapshots"][-1]["bulk_temp_c"]-runs[1]["snapshots"][-1]["bulk_temp_c"])}
    return {"schema":"alp-h10-ifs72-thermal-feedback/1","operational":False,
            "input_sha256":hashlib.sha256(raw).hexdigest(),"source_archives":ARCHIVES,
            "basis":"radiation_only_conditional_sensitivity","scenarios":results,
            "limitations":["Bulk temperature equals skin temperature by hypothesis.",
                           "Native three-hour radiation means held constant within each interval; no meteorological temporal interpolation.",
                           "No turbulent exchange, ground heat, precipitation, snowmaking, conduction or observed initial snow.",
                           "A finer numerical step is not a finer meteorological resolution."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=build(a.receipt.read_bytes())
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:{"final":v["feedback"][0]["snapshots"][-1],"step_difference_c":v["final_temperature_step_difference_c"]} for k,v in result["scenarios"].items()}))
