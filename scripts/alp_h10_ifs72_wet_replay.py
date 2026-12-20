"""Conditional IFS72 dry/wet sensitivity using the shared GEO-05 enthalpy bucket."""
import argparse
import json
from pathlib import Path

from alp_surface_energy import finite, SIGMA
from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_h10_ifs72_coupled_replay import endpoints, interpolate, verify_atmosphere_zip, digest
from geo05_grandvalira_liquid_retention import state, advance, CI, LF
from geo05_grandvalira_turbulent_interval import turbulent

ATM_SHA = "a44d6fcf2d1cc75d014d0d7ffe79b78ae4cdc4f8fb3f2c8e21934a4f0cf686f3"
TOTALS = ("melt","refreeze","drain","vapor","rain","heat","vapor_adv","rain_enthalpy")


def simulate(rad, atm, *, swe, t0, albedo, cap, coefficient, dt):
    if (len(rad)!=24 or type(dt) is not int or dt<=0 or DURATION%dt
            or not all(finite(v) for v in (swe,t0,albedo,cap,coefficient))
            or swe<=0 or not -50<=t0<=0 or not 0<=albedo<=1
            or not 0<=cap<1 or not 0<=coefficient<=.02):
        raise ValueError("invalid conditional scenario")
    m=swe
    e0=m*CI*t0
    e=e0
    totals={k:0. for k in TOTALS}
    flux={k:0. for k in ("shortwave","longwave","sensible","latent")}
    elapsed=wet_seconds=0
    first_wet=None
    snapshots=[]
    reason="COMPLETE"
    for i,(sw,lw) in enumerate(rad):
        a,b=atm.get(3*i),atm.get(3*(i+1))
        if a is None or b is None:
            reason="MISSING_ADJACENT_ENDPOINT"
            break
        for offset in range(0,DURATION,dt):
            forcing=interpolate(a,b,(offset+dt/2)/DURATION)
            _,_,ts=state(m,e)
            h,_,mdot=turbulent(forcing["air_c"],forcing["dewpoint_c"],
                               forcing["pressure_hpa"],forcing["wind_ms"],ts,coefficient)
            s=(1-albedo)*sw
            l=.99*(lw-SIGMA*(ts+273.15)**4)
            nonlatent=s+l+h
            try:
                mn,en,ledger=advance(m,e,nonlatent,mdot*dt,0.,0.,cap,dt)
            except ValueError:
                reason="BUCKET_DOMAIN_REJECTED"
                break
            m,e=mn,en
            elapsed+=dt
            for k in TOTALS:
                totals[k]+=ledger[k]
            for k,v in (("shortwave",s*dt),("longwave",l*dt),("sensible",h*dt),
                        ("latent",ledger["heat"]-nonlatent*dt)):
                flux[k]+=v
            if state(m,e)[1]>0:
                wet_seconds+=dt
                if first_wet is None:
                    first_wet=elapsed
        ice,liq,t=state(m,e)
        snapshots.append({"elapsed_seconds":elapsed,"swe":m,"ice":ice,
                          "liquid":liq,"bulk_temp_c":t})
        if reason!="COMPLETE":
            break
    mass=m-swe-totals["vapor"]-totals["rain"]+totals["drain"]
    energy=e-e0-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]
    if abs(mass)>1e-7 or abs(energy)>1e-4 or abs(sum(flux.values())-totals["heat"])>1e-4:
        raise ArithmeticError("integrated wet bucket closure failed")
    return {"complete":reason=="COMPLETE" and elapsed==24*DURATION,
            "elapsed_seconds":elapsed,"termination":reason,"dt_seconds":dt,
            "first_wet_endstep_seconds":first_wet,"wet_endstep_count_seconds":wet_seconds,
            "totals":totals,"flux_energy_j_m2":flux,"snapshots":snapshots,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def build(rad_raw, atm_raw, *, rad_sha):
    if digest(rad_raw)!=rad_sha:
        raise ValueError("radiation receipt digest differs")
    rad=paired(json.loads(rad_raw))
    atm=endpoints(json.loads(atm_raw))
    scenarios=[]
    for t0 in (-5.,-10.):
        for cap in (.02,.05):
            for coeff in (.001,.002,.004):
                runs=[simulate(rad,atm,swe=100.,t0=t0,albedo=.8,cap=cap,coefficient=coeff,dt=d)
                      for d in (300,120)]
                same=runs[0]["elapsed_seconds"]==runs[1]["elapsed_seconds"]>0
                scenarios.append({"initial_temp_c":t0,"capacity_mass_fraction":cap,
                                  "transfer_coefficient":coeff,"runs":runs,
                                  "same_end_support":same,
                                  "final_temperature_step_difference_c":abs(
                                    runs[0]["snapshots"][-1]["bulk_temp_c"]-
                                    runs[1]["snapshots"][-1]["bulk_temp_c"]) if same else None})
    return {"schema":"alp-h10-ifs72-wet-replay/1","operational":False,"calibrated":False,
            "cycle_utc":"2026-12-18T06:00:00Z","native_cell":[42.5,2.],
            "radiation_receipt_sha256":rad_sha,"atmospheric_receipt_sha256":digest(atm_raw),
            "initial_swe":100.,"albedo":.8,"scenarios":scenarios,
            "limitations":["Radiation interval means fixed; atmospheric endpoint interpolation is a hypothesis.",
                           "Shared homogeneous equilibrium ice/liquid bucket; bulk equals skin temperature.",
                           "Liquid-first vapor partition; neutral bulk transfer is not calibrated.",
                           "Retention cap is post-drain total mass fraction; immediate drainage at 0 C.",
                           "No precipitation, ground heat, snowmaking, conduction or observed initialization.",
                           "Wet onset and duration are end-of-step diagnostics, not exact event times."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("radiation","atmosphere-archive","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--radiation-sha",required=True)
    a=p.parse_args()
    raw=verify_atmosphere_zip(a.atmosphere_archive,ATM_SHA)
    result=build(a.radiation.read_bytes(),raw,rad_sha=a.radiation_sha)
    result["atmosphere_archive_sha256"]=ATM_SHA
    result["provenance"]="pinned atmospheric ZIP verified; radiation receipt requires independent reconstruction"
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"complete_trials":sum(t["complete"] for s in result["scenarios"] for t in s["runs"]),
                      "total_trials":sum(len(s["runs"]) for s in result["scenarios"])}))
