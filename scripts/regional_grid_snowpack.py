#!/usr/bin/env python3
"""Native SWE snowpack sensitivity using the ALP mass bucket, archived ECMWF ENS."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import regional_grid_5d as grid
import regional_grid_phase as phase
import regional_grid_slr as slr
from alp_microclimate import dew
from alp_snowpack import advance, PARAMS
from weather_core import wet_bulb_psychro

SCENARIOS={"bare":(0,300),"initial30":(30,300),"initial90":(90,450)}
DENSITIES=("fixed120","kuchera")

# Uncalibrated scenario parameters; not retrieved or measured snow properties.
ALBEDO_SCENARIO={"fresh":.85,"aged":.55,"initial":.70,"tau_cold_h":120.,
                 "tau_warm_h":48.,"refresh_swe_mm":5.}

def refresh_albedo(previous,t,swe,ice,config):
    if not all(grid.finite(v) for v in (previous,t,swe,ice)) or min(swe,ice)<0:
        raise ValueError("invalid albedo forcing")
    fresh,aged=config["fresh"],config["aged"]
    tau=config["tau_cold_h"] if t<0 else config["tau_warm_h"]
    if not 0<=aged<=previous<=fresh<=1 or tau<=0 or config["refresh_swe_mm"]<=0:
        raise ValueError("invalid albedo scenario")
    aged_hour=aged+(previous-aged)*math.exp(-1/tau)
    if ice==0 and swe>0:
        return fresh
    return fresh-(fresh-aged_hour)*math.exp(-swe/config["refresh_swe_mm"])

def run_member(ts,data,mid,loc,start,end,*,radiation=False,albedo_config=None):
    ix={t:i for i,t in enumerate(ts)}
    n=int((end-start).total_seconds()/3600)
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,n+1)]
    if any(t not in ix for t in expected): return None,"MISSING_INTERVAL"
    scenarios={(s,d):(float(m),0.,m/rho) for s,(m,rho) in SCENARIOS.items() for d in DENSITIES}
    series={k:[] for k in scenarios}; fluxes=Counter()
    albedos={k:albedo_config['initial'] for k in scenarios} if albedo_config is not None else {}
    for stamp in expected:
        i=ix[stamp]
        t,rh,p,pr,swe,snow=(data[k][mid][i] for k in ("temperature_2m","relative_humidity_2m","surface_pressure","precipitation",slr.SWE,"snowfall"))
        if not all(grid.finite(v) for v in (t,rh,p,pr,swe,snow)) or min(pr,swe,snow)<0 or not -100<t<60 or not 0<rh<=100 or not 500<p<=1100:
            return None,"MISSING_OR_INVALID_FORCING"
        if swe>pr+0.15 or abs(snow-.7*swe)>.15:
            return None,"MASS_CONFLICT"
        # Provider rounding can produce a small SWE>precipitation difference.
        # Keep the native solid mass; explicitly ledger the effective total adjustment.
        effective_pr=max(pr,swe)
        fluxes["rounding_adjustment_mm"]+=effective_pr-pr
        fluxes["native_precip_mm"]+=pr
        fluxes["native_swe_mm"]+=swe
        td=dew(t,rh)
        tw=wet_bulb_psychro(t,td,p) if td is not None else None
        if not grid.finite(tw):return None,"WET_BULB_INVALID"
        ratio=slr.ratio(data,mid,i,loc[2]) if swe>0 else 10
        if not grid.finite(ratio) or not 4<=ratio<=25:return None,"SLR_INVALID"
        rad=0.
        if radiation:
            v=data["shortwave_radiation"][mid][i]
            if not grid.finite(v) or not 0<=v<=1500:return None,"SHORTWAVE_INVALID"
            rad=v*.0036  # previous-hour mean W/m2 to MJ/m2
            fluxes["shortwave_mj_m2"]+=rad
        for (s,d),state in list(scenarios.items()):
            rho=PARAMS["fresh_density_kg_m3"] if d=="fixed120" else 1000/ratio
            alpha=None
            if albedo_config is not None:
                alpha=refresh_albedo(albedos[(s,d)],t,swe,state[0],albedo_config)
                albedos[(s,d)]=alpha
            nxt,f=advance(state,t,tw,effective_pr,rad,natural_swe_mm=swe,fresh_density_kg_m3=rho,radiation_transmission=1. if radiation else None,snow_albedo=alpha)
            scenarios[(s,d)]=nxt
            ice,liquid,vol=nxt
            series[(s,d)].append({"swe_mm":ice+liquid,"depth_cm":100*vol,
                "runoff_mm":f["runoff_mm"],"melt_mm":f["melt_mm"],"refreeze_mm":f["refreeze_mm"],
                "mass_residual_mm":f["mass_residual_mm"],"snow_albedo":alpha if ice>0 else None})
    return {"series":series,"fluxes":dict(fluxes)},None

def summarize(ts,data,loc,start,end,*,radiation=False):
    members=[];reject=Counter()
    for mid in sorted(data["snowfall"],key=str):
        result,reason=run_member(ts,data,mid,loc,start,end,radiation=radiation)
        if result is None:reject[reason]+=1
        else:members.append((str(mid),result))
    result={"complete_members":len(members),"rejections":dict(reject),"scenarios":{}}
    if len(members)!=phase.N:return result
    for s,(initial,_) in SCENARIOS.items():
        for d in DENSITIES:
            k=(s,d);label=s+"/"+d
            final={};hourly=[]
            for j in range(len(members[0][1]["series"][k])):
                hourly.append({v:slr.residual.stats([m["series"][k][j][v] for _,m in members]) for v in ("swe_mm","depth_cm")})
            for v in ("runoff_mm","melt_mm","refreeze_mm"):
                final[v]=slr.residual.stats([sum(x[v] for x in m["series"][k]) for _,m in members])
            final.update(hourly[-1])
            residuals=[abs(initial+m["fluxes"]["native_precip_mm"]+m["fluxes"]["rounding_adjustment_mm"]-
                           m["series"][k][-1]["swe_mm"]-sum(x["runoff_mm"] for x in m["series"][k])) for _,m in members]
            final["max_abs_mass_residual_mm"]=max(residuals)
            if max(residuals)>1e-7:raise ArithmeticError("period mass balance")
            result["scenarios"][label]={"final":final,"hourly":hourly}
    # Density changes volume, not mass. Check paired trajectories, not just percentiles.
    for _,m in members:
        for s in SCENARIOS:
            a,b=(m["series"][(s,d)] for d in DENSITIES)
            if any(abs(x["swe_mm"]-y["swe_mm"])>1e-8 for x,y in zip(a,b)):
                raise ArithmeticError("density changes mass")
    result["native_precip_mm"]=slr.residual.stats([m["fluxes"]["native_precip_mm"] for _,m in members])
    result["native_swe_mm"]=slr.residual.stats([m["fluxes"]["native_swe_mm"] for _,m in members])
    result["rounding_adjustment_mm"]=slr.residual.stats([m["fluxes"]["rounding_adjustment_mm"] for _,m in members])
    if radiation:
        result["shortwave_mj_m2"]=slr.residual.stats([m["fluxes"].get("shortwave_mj_m2",0.) for _,m in members])
    return result

def replay(src,out):
    m=json.loads((src/"manifest.json").read_text())
    start,end=map(dt.datetime.fromisoformat,(m["start"],m["end"]))
    report={"experimental":True,"calibrated":False,"source_manifest_sha256":hashlib.sha256((src/"manifest.json").read_bytes()).hexdigest(),
        "period":[m["start"],m["end"]],"nodes":{},"initial_conditions":SCENARIOS,
        "note":"Native surface only. Explicit degree-hour scenario: radiation set to zero as a sensitivity, not observed radiation. No wind transport, sublimation or observed initial snowpack. SWE includes retained liquid."}
    for key,rec in m["nodes"].items():
        if not rec.get("file"):continue
        if Path(rec["file"]).name!=rec["file"]:raise ValueError("invalid path")
        raw=(src/rec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=rec["sha256"]:raise ValueError("hash mismatch")
        row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=rec.get("location") or not all(grid.finite(v) for v in loc):raise ValueError("location mismatch")
        audit,active,missing,bad=phase.prepare(row)
        item={"location":loc,"unsupported_levels":missing,"invalid_fields":bad}
        report["nodes"][key]=item
        if bad:continue
        ts,data=slr.parse(row,active)
        item.update(summarize(ts,data,loc,start,end))
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    compact={k:{**{a:b for a,b in r.items() if a!="scenarios"},
                "scenarios":{s:v["final"] for s,v in r.get("scenarios",{}).items()}} for k,r in report["nodes"].items()}
    print(json.dumps({"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r.get("complete_members")==phase.N for r in report["nodes"].values())

def selftest():
    a,f=advance((0.,0.,0.),-4,-5,10,0,natural_swe_mm=8,fresh_density_kg_m3=100)
    b,g=advance((0.,0.,0.),-4,-5,10,0,natural_swe_mm=8,fresh_density_kg_m3=200)
    assert a[:2]==b[:2] and a[2]>b[2]
    assert f["natural_mm"]==8 and f["rain_mm"]==2
    assert abs(sum(a[:2])+f["runoff_mm"]-10)<1e-8
    try:advance((0.,0.,0.),-4,-5,10,0,natural_swe_mm=11)
    except ValueError:pass
    else:raise AssertionError("invalid mass accepted")
    assert advance((0.,0.,0.),-4,-5,10,0)==advance((0.,0.,0.),-4,-5,10,0,natural_swe_mm=10,fresh_density_kg_m3=120)
    print("native snowpack selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("phase"))
    p.add_argument("--out",type=Path,default=Path("regional-snowpack-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if replay(a.source,a.out) else 2)
