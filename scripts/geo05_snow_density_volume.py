#!/usr/bin/env python3
"""Conditional dry-snow volume evolution; no inferred wet-pack depth."""
import argparse
import json
import math
from pathlib import Path

ICE_DENSITY=917.
STEPS=(300,120)


def finite(*v):
    return all(type(x) in (int,float) and math.isfinite(x) for x in v)


def dry_volume_step(mass,depth,*,natural_rate,natural_density,produced_rate,
                    produced_density,target_density,compaction_h,dt_h):
    """Mass in kg/m², depth in m, deposition in kg/m²/h, k in h^-1.

    Solve dV/dt = rn/rhon + rp/rhop - k*(V-M/rhotarget),
    dM/dt = rn+rp. Valid only for dry deposition and settlement, no ablation.
    The target and k are explicit scenario inputs, not calibrated snow physics.
    """
    if not finite(mass,depth,natural_rate,natural_density,produced_rate,
                  produced_density,target_density,compaction_h,dt_h):
        raise ValueError("Unknown or nonfinite input")
    if not (mass>0 and depth>0 and natural_rate>=0 and produced_rate>=0
            and 0<natural_density<=target_density<=ICE_DENSITY
            and 0<produced_density<=target_density and 0<=compaction_h<=10
            and 0<dt_h<=24):
        raise ValueError("Invalid dry-volume scenario")
    rho=mass/depth
    if rho>target_density+1e-8:
        raise ValueError("Compaction target below initial density")
    rate=natural_rate+produced_rate
    vdot=natural_rate/natural_density+produced_rate/produced_density
    mn=mass+rate*dt_h
    free_volume=depth+vdot*dt_h
    if compaction_h==0:
        vn=free_volume
    else:
        k=compaction_h
        # Exact response to constant mass input over the step.
        relax=-math.expm1(-k*dt_h)
        excess=max(0.,depth-mass/target_density)
        source_excess=vdot-rate/target_density
        vn=mn/target_density+excess*(1-relax)+source_excess*relax/k
    if not finite(mn,vn) or vn<=0 or vn>free_volume+1e-10 or mn/vn>target_density+1e-8:
        raise ArithmeticError("Dry volume invariant failed")
    return {"swe_mm":mn,"depth_m":vn,"density_kg_m3":mn/vn,
            "added_natural_kg_m2":natural_rate*dt_h,
            "added_produced_kg_m2":produced_rate*dt_h,
            "uncompacted_depth_m":free_volume,
            "settlement_m":max(0.,free_volume-vn)}


def diagnostic(mass,depth,*,liquid_mass,melt,refreeze,drain,rain,vapor,**inputs):
    # This pilot has no geometry law for wet snow, mass loss, or phase change.
    if not finite(liquid_mass,melt,refreeze,drain,rain,vapor):
        return {"status":"UNKNOWN_FORCING","depth_m":None,"density_kg_m3":None}
    if min(liquid_mass,melt,refreeze,drain,rain)<0:
        raise ValueError("Invalid phase ledger")
    if any(v!=0 for v in (liquid_mass,melt,refreeze,drain,rain,vapor)):
        return {"status":"UNKNOWN_OUTSIDE_DRY_DOMAIN","depth_m":None,"density_kg_m3":None}
    return {"status":"CONDITIONAL_DRY",**dry_volume_step(mass,depth,**inputs)}


def simulate(natural_density,produced_density,k,dt):
    if type(dt)!=int or dt not in STEPS:
        raise ValueError("Unsupported step")
    # 3h prescribed dry deposition, then 3h settlement only.
    mass,depth=25.,.125
    snapshots=[]
    total_settlement=0.
    for sec in range(0,6*3600,dt):
        cold=sec<3*3600
        d=dry_volume_step(mass,depth,natural_rate=1. if cold else 0.,
                          natural_density=natural_density,produced_rate=2. if cold else 0.,
                          produced_density=produced_density,target_density=550.,
                          compaction_h=k,dt_h=dt/3600)
        mass,depth=d["swe_mm"],d["depth_m"]
        total_settlement+=d["settlement_m"]
        if (sec+dt)%3600==0:
            snapshots.append({"hour":(sec+dt)//3600,**d})
    expected=25.+3*(1.+2.)
    free=.125+3/natural_density+6/produced_density
    if abs(mass-expected)>1e-8 or abs(free-depth-total_settlement)>1e-10:
        raise ArithmeticError("Dry volume/mass ledger failed")
    return {"swe_mm":mass,"depth_m":depth,"density_kg_m3":mass/depth,
            "uncompacted_depth_m":free,"settlement_m":total_settlement,
            "mass_residual_kg_m2":mass-expected,"volume_residual_m":free-depth-total_settlement,
            "history":snapshots}


def replay():
    results={}
    for rn in (80.,150.,250.):
        for rp in (300.,450.):
            for k in (0.,.03,.10):
                a,b=(simulate(rn,rp,k,d) for d in STEPS)
                results[f"natural={rn:g};produced={rp:g};k={k:g}"]={"300s":a,"120s":b}
    checks={"mass":max(abs(v[s]["mass_residual_kg_m2"]) for v in results.values() for s in ("300s","120s")),
            "volume":max(abs(v[s]["volume_residual_m"]) for v in results.values() for s in ("300s","120s")),
            "depth_step_difference_m":max(abs(v["300s"]["depth_m"]-v["120s"]["depth_m"]) for v in results.values())}
    return {"schema":"geo05-dry-density-volume/1","operational":False,"calibrated":False,
            "forcing":"SYNTHETIC","actual_depth":None,"actual_density":None,
            "scenarios":results,"checks":checks,
            "limitations":["Prescribed bulk densities, compaction coefficient and asymptotic density; no empirical calibration.",
                           "Dry-only additive incoming volume and first-order settlement; no wet metamorphism, grooming or stratigraphy.",
                           "No ablation, vapor exchange, redistribution, rain, melt, refreeze or drainage.",
                           "No actual SWE/depth observations used. Wet states return UNKNOWN, never reuse dry density silently."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"checks":d["checks"],"scenarios":{k:{x:v["120s"][x] for x in ("swe_mm","depth_m","density_kg_m3","settlement_m")} for k,v in d["scenarios"].items()}}))
