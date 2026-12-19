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
from geo05_h10_dispatch_deposition import deposition_schedule, substep_input
from geo05_grandvalira_turbulent_interval import turbulent
from alp_h10_ifs72_wet_replay import simulate as baseline
from alp_h10_stable_exchange import exchange

MODES=("omit_non_snow","assume_liquid_at_0c")


def witnesses(rows):
    # One authoritative LP implementation, including its independent cumulative checks.
    result = bounds(rows)
    choices = {w["name"]: w for w in result["joint_witnesses"]}
    if len(choices) != 9:
        raise ValueError("nine distinct joint trajectory labels required")
    return choices


def simulate(rad,atm,intervals,*,mode,dt,swe=100.,t0=-5.,albedo=.8,cap=.02,coefficient=.002,
             snow_temperature_mode="AIR_CAPPED", produced_dispatch=None,
             produced_area_m2=None, produced_liquid_fraction=None, produced_temperature_c=0.,
             stability=None, record_phase_steps=False):
    if type(record_phase_steps) is not bool:
        raise ValueError("record_phase_steps must be bool")
    if (snow_temperature_mode not in ("AIR_CAPPED", "ZERO_C") or type(dt) is not int
            or len(rad)!=24 or len(intervals)!=24 or mode not in MODES or dt not in (300,120)
            or not all(finite(v) for v in (swe,t0,albedo,cap,coefficient)) or swe<=0
            or not -50<=t0<=0 or not 0<=albedo<=1 or not 0<=cap<1 or not 0<=coefficient<=.02):
        raise ValueError("invalid scenario")
    for i,r in enumerate(intervals):
        if (r["start_h"]!=3*i or r["end_h"]!=3*(i+1)
                or any(not finite(r[k]) or r[k]<0 for k in ("snow_mm","non_snow_mm"))):
            raise ValueError("invalid precipitation interval")
    schedule=None
    if produced_dispatch is not None:
        schedule=deposition_schedule(produced_dispatch,area_m2=produced_area_m2,
                                     liquid_fraction=produced_liquid_fraction,
                                     temperature_c=produced_temperature_c)
    elif produced_area_m2 is not None or produced_liquid_fraction is not None or produced_temperature_c!=0.:
        raise ValueError("deposition parameters require an explicit dispatch")
    stability_diagnostic=None
    if stability is not None:
        if (type(stability) is not dict or set(stability)!={"ri_cap","wind_floor","z0"}
                or not all(finite(v) for v in stability.values())
                or not 0<=stability["ri_cap"]<=.2 or not 0<=stability["wind_floor"]<=.5
                or not 0<stability["z0"]<.1):
            raise ValueError("invalid experimental stability policy")
        stability_diagnostic={"parameters":dict(stability),"regime_seconds":{},
                              "stable_cap_seconds":0,"wind_floor_seconds":0,
                              "factor_seconds":0.,"min_factor":None,"max_factor":None,
                              "unsupported_step":None}
    m=swe
    e0=e=swe*CI*t0
    totals={k:0. for k in TOTALS}
    omitted=0.
    elapsed=0
    snapshots=[]
    phase_steps=[] if record_phase_steps else None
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
            production=(substep_input(schedule,start_seconds=elapsed,dt_seconds=dt)
                        if schedule is not None else
                        {"produced_mass":0.,"produced_temp":0.,"produced_liquid_fraction":0.})
            try:
                mn,en,d=deposit(m,e,natural_mass=solid,natural_temp=(min(0.,forcing["air_c"]) if snow_temperature_mode == "AIR_CAPPED" else 0.),
                                **production)
                _,mixed_liquid,ts=state(mn,en)
                diag=None
                if stability is None:
                    h,_,mdot=turbulent(forcing["air_c"],forcing["dewpoint_c"],forcing["pressure_hpa"],
                                        forcing["wind_ms"],ts,coefficient)
                else:
                    diag=exchange(forcing["air_c"],forcing["dewpoint_c"],forcing["pressure_hpa"],
                                  forcing["wind_ms"],ts,coefficient,**stability)
                    if diag["status"]!="CONDITIONAL":
                        reason=diag["status"]
                        stability_diagnostic["unsupported_step"]={"elapsed_seconds":elapsed,
                                                                  "diagnostic":diag}
                        break
                    h,mdot=diag["sensible_w_m2"],diag["vapor_mass_kg_m2_s"]
                q=(1-albedo)*sw+.99*(lw-SIGMA*(ts+273.15)**4)+h
                mn,en,ledger=advance(mn,en,q,mdot*dt,rain,0.,cap,dt)
            except ValueError:
                reason="BUCKET_DOMAIN_REJECTED"
                break
            if record_phase_steps:
                before_ice,before_liquid,_=state(m,e)
                after_ice,after_liquid,_=state(mn,en)
                # Same wet-first vapor partition as the existing advance().
                dm=ledger["vapor"]
                dl=(max(dm,-mixed_liquid) if dm<0 else dm) if mixed_liquid>0 else 0.
                di=dm-dl
                expected_ice=(before_ice+d["natural_mass"]+d["produced_ice_input"]
                              +d["mix_refreeze"]+di-ledger["melt"]+ledger["refreeze"])
                expected_liquid=(before_liquid+d["produced_liquid_input"]-d["mix_refreeze"]
                                 +dl+ledger["rain"]+ledger["melt"]-ledger["refreeze"]-ledger["drain"])
                ri,rl=after_ice-expected_ice,after_liquid-expected_liquid
                if max(abs(ri),abs(rl))>1e-8:
                    raise ArithmeticError("substep phase ledger failed")
                phase_steps.append({"start_seconds":elapsed,"end_seconds":elapsed+dt,
                    "ice_before":before_ice,"liquid_before":before_liquid,
                    "natural_ice":d["natural_mass"],"produced_ice":d["produced_ice_input"],
                    "produced_liquid":d["produced_liquid_input"],"mix_refreeze":d["mix_refreeze"],
                    "vapor_ice":di,"vapor_liquid":dl,"rain":ledger["rain"],
                    "melt":ledger["melt"],"refreeze":ledger["refreeze"],"drain":ledger["drain"],
                    "ice_after":after_ice,"liquid_after":after_liquid,
                    "ice_residual":ri,"liquid_residual":rl})
            ledger.update(d)
            ledger["refreeze"]+=d["mix_refreeze"]
            m,e=mn,en
            for k in TOTALS:
                totals[k]+=ledger[k]
            omitted+=other-rain
            elapsed+=dt
            if diag is not None:
                s=stability_diagnostic
                regimes=s["regime_seconds"]
                regimes[diag["regime"]]=regimes.get(diag["regime"],0)+dt
                s["stable_cap_seconds"]+=dt*int(diag["stable_cap_applied"])
                s["wind_floor_seconds"]+=dt*int(diag["wind_floor_applied"])
                factor=diag["factor"]
                s["factor_seconds"]+=factor*dt
                s["min_factor"]=factor if s["min_factor"] is None else min(s["min_factor"],factor)
                s["max_factor"]=factor if s["max_factor"] is None else max(s["max_factor"],factor)
        ice,liq,t=state(m,e)
        snapshots.append({"elapsed_seconds":elapsed,"swe":m,"ice":ice,"liquid":liq,"bulk_temp_c":t})
        if reason!="COMPLETE":
            break
    mass=m-swe-totals["natural_mass"]-totals["produced_mass"]-totals["vapor"]-totals["rain"]+totals["drain"]
    energy=e-e0-totals["natural_enthalpy"]-totals["produced_enthalpy"]-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]
    if abs(mass)>1e-7 or abs(energy)>1e-4:
        raise ArithmeticError("precipitation replay closure failed")
    # Verify transfer separately from conservation of the bucket. For an
    # interrupted replay count only the consumed fraction of each interval.
    from math import fsum
    consumed = [max(0., min(1., (elapsed-i*DURATION)/DURATION))
                for i in range(len(intervals))]
    expected_snow = fsum(v["snow_mm"]*f for v,f in zip(intervals,consumed))
    expected_other = fsum(v["non_snow_mm"]*f for v,f in zip(intervals,consumed))
    transfer_snow = totals["natural_mass"]-expected_snow
    transfer_other = totals["rain"]+omitted-expected_other
    if max(abs(transfer_snow),abs(transfer_other))>1e-8:
        raise ArithmeticError("precipitation transfer closure failed")
    expected_produced=0.
    expected_ice=expected_liquid=expected_enthalpy=0.
    if schedule is not None:
        fractions=[max(0.,min(1.,(elapsed-h*3600)/3600)) for h in range(72)]
        expected_produced=fsum(x["produced_mass_kg_m2"]*f for x,f in zip(schedule["hours"],fractions))
        expected_liquid=expected_produced*schedule["liquid_fraction"]
        expected_ice=expected_produced-expected_liquid
        expected_enthalpy=expected_ice*CI*schedule["temperature_c"]+LF*expected_liquid
    produced_residual=totals["produced_mass"]-expected_produced
    produced_enthalpy_residual=totals["produced_enthalpy"]-expected_enthalpy
    if (max(abs(produced_residual),abs(totals["produced_ice_input"]-expected_ice),
            abs(totals["produced_liquid_input"]-expected_liquid))>1e-8
            or abs(produced_enthalpy_residual)>1e-4):
        raise ArithmeticError("produced snow transfer closure failed")
    if stability_diagnostic is not None:
        if sum(stability_diagnostic["regime_seconds"].values())!=elapsed:
            raise ArithmeticError("stability support accounting mismatch")
        stability_diagnostic["mean_factor"]=stability_diagnostic["factor_seconds"]/elapsed if elapsed else None
    if record_phase_steps and len(phase_steps)*dt!=elapsed:
        raise ArithmeticError("phase step coverage mismatch")
    return {"complete":reason=="COMPLETE" and elapsed==24*DURATION,
            **({"phase_steps":phase_steps,"phase_steps_schema":"h10-phase-steps/1"} if record_phase_steps else {}),
            **({"stability":stability_diagnostic} if stability_diagnostic is not None else {}),
            "produced_transfer_residual_mm":produced_residual,
            "produced_enthalpy_transfer_residual_j_m2":produced_enthalpy_residual,
            "produced_deposition":None if schedule is None else {
                "area_m2":schedule["area_m2"],"liquid_fraction":schedule["liquid_fraction"],
                "temperature_c":schedule["temperature_c"],
                "scheduled_mass_kg_m2":schedule["totals"]["produced_mass_kg_m2"],
                "consumed_mass_kg_m2":expected_produced,
                "weather_unknown_hours":schedule["weather_unknown_hours"],
                "actual_production":None,"remaining_mass_by_origin":None},
            "snow_transfer_residual_mm":transfer_snow,
            "non_snow_transfer_residual_mm":transfer_other,
            "elapsed_seconds":elapsed,"termination":reason,"dt_seconds":dt,"mode":mode,
            "omitted_non_snow_mm":omitted,"totals":totals,"snapshots":snapshots,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def acceptance(runs,controls,choices):
    """Complete scientific execution gate, not an observational skill score."""
    expected={(name,mode,dt) for name in choices for mode in MODES for dt in (300,120)}
    keys=[(r["trajectory"],r["mode"],r["dt_seconds"]) for r in runs]
    control_steps=[r["dt_seconds"] for r in controls]
    if len(choices)!=9 or len(keys)!=36 or set(keys)!=expected or sorted(control_steps)!=[120,300]:
        raise ArithmeticError("incomplete or duplicated replay matrix")
    def complete(r):
        return r["complete"] is True and r["elapsed_seconds"]==24*DURATION and r["termination"]=="COMPLETE"
    complete_trials=sum(complete(r) for r in runs)
    complete_controls=sum(complete(r) for r in controls)
    return {"complete_trials":complete_trials,"trials":len(runs),
            "complete_controls":complete_controls,"controls":len(controls),
            "status":"PASS" if complete_trials==36 and complete_controls==2 else "INCOMPLETE"}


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
            "execution_acceptance":acceptance(runs,controls,choices),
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
        if count!=125:
            raise ValueError("incomplete fresh atmosphere decode")
        rad=root/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad,paths["selective"])
        result=build(rad.read_bytes(),atm,load(paths["precipitation"]))
        result.update(restored_archives=restores,fresh_atmosphere_fields=count,
                      fresh_radiation_fields=48,fresh_precipitation_fields=50)
    out.mkdir(parents=True,exist_ok=True)
    (out/"precipitation-snow-replay.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    runs=result["runs"]
    print(json.dumps({"fresh_fields":count+result["fresh_radiation_fields"]+result["fresh_precipitation_fields"],
                      "trajectories":len(result["trajectories"]),
                      **result["execution_acceptance"],
                      "max_mass_residual":max(abs(r["mass_residual_kg_m2"]) for r in runs),
                      "max_energy_residual":max(abs(r["energy_residual_j_m2"]) for r in runs)}))
    if result["execution_acceptance"]["status"]!="PASS":
        raise ArithmeticError("incomplete scientific replay; see local receipt")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
