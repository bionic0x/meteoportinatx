#!/usr/bin/env python3
"""Replay terrain snowpack forcing with optional snow-aging albedo; no new API calls."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_phase as phase
import regional_grid_snowpack as pack
import regional_grid_terrain_snowpack as terrain
import regional_grid_terrain_solar as solar

def metrics(series):
    return {"depth_cm":series[-1]["depth_cm"],"swe_mm":series[-1]["swe_mm"],
            **{k:sum(h[k] for h in series) for k in ("melt_mm","runoff_mm","refreeze_mm")}}

def compare(ts,data,loc,site,start,end):
    rad,rejections=terrain.projected(ts,data,loc,site,start,end)
    modes={}
    for mode in terrain.MODES:
        d={**data,"shortwave_radiation":rad[mode]}
        rows=[];bad=Counter()
        for mid in sorted(data["snowfall"],key=str):
            a,err=pack.run_member(ts,d,mid,loc,start,end,radiation=True)
            b,err2=pack.run_member(ts,d,mid,loc,start,end,radiation=True,albedo_config=pack.ALBEDO_SCENARIO)
            if a is None or b is None:
                bad[str(err or err2)]+=1;continue
            row={"member":str(mid),"scenarios":{}}
            for k,series in a["series"].items():
                label="/".join(k);other=b["series"][k]
                x,y=metrics(series),metrics(other)
                mass=k[0];initial=pack.SCENARIOS[mass][0]
                for result,metrics_ in ((a,x),(b,y)):
                    residual=initial+result["fluxes"]["native_precip_mm"]+result["fluxes"]["rounding_adjustment_mm"]-metrics_["swe_mm"]-metrics_["runoff_mm"]
                    if abs(residual)>1e-7:raise ArithmeticError("period mass balance")
                row["scenarios"][label]={"fixed":x,"dynamic":y,"delta":{f:y[f]-x[f] for f in x},
                    "albedo_hourly":[h["snow_albedo"] for h in other]}
            rows.append(row)
        result={"complete_members":len(rows),"rejections":dict(bad),"scenarios":{},"members":rows}
        if len(rows)==phase.N:
            for label in rows[0]["scenarios"]:
                entries=[r["scenarios"][label] for r in rows]
                result["scenarios"][label]={k:{f:slr.residual.stats([r[k][f] for r in entries]) for f in entries[0][k]}
                    for k in ("fixed","dynamic","delta")}
                result["scenarios"][label]["final_albedo"]=slr.residual.stats([r["albedo_hourly"][-1] for r in entries]) if all(grid.finite(r["albedo_hourly"][-1]) for r in entries) else None
        modes[mode]=result
    return {"state":"COMPLETE" if all(v["complete_members"]==phase.N for v in modes.values()) else "UNKNOWN",
            "projection_rejections":rejections,"modes":modes}

def replay(src,out):
    raw_m=(src/"manifest.json").read_bytes();m=json.loads(raw_m)
    if m.get("schema")!="regional-terrain-snowpack/1":raise ValueError("unexpected source schema")
    start,end=map(dt.datetime.fromisoformat,m["period"])
    for path,sha in m["terrain_tile_sha256"].items():
        if hashlib.sha256((solar.ROOT/path).read_bytes()).hexdigest()!=sha:raise ValueError("terrain digest mismatch")
    report={"experimental":True,"calibrated":False,"source_manifest_sha256":hashlib.sha256(raw_m).hexdigest(),
        "period":m["period"],"parameters":pack.ALBEDO_SCENARIO,"sites":{},
        "note":"Uncalibrated snow optical aging and refresh sensitivity. Fixed 0.75 baseline. Native thermodynamics unchanged; same hourly forcing. No observed albedo or snow age. Additive degree-hour plus shortwave is not a full energy balance."}
    for rec in m["nodes"].values():
        if not rec.get("file"):continue
        if Path(rec["file"]).name!=rec["file"]:raise ValueError("invalid path")
        raw=(src/rec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=rec["sha256"]:raise ValueError("forcing digest mismatch")
        row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=rec.get("location") or not all(grid.finite(v) for v in loc):raise ValueError("location mismatch")
        ts,data=slr.parse(row,terrain.FIELDS)
        for sid,s in rec["sites"].items():
            if "terrain" in s:
                report["sites"][sid]={"location":loc,**compare(ts,data,loc,s["terrain"],start,end)}
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    compact={sid:{"state":s["state"],"projection_rejections":s["projection_rejections"],
        "modes":{k:{"complete_members":v["complete_members"],"rejections":v["rejections"],
            "initial30_kuchera":v["scenarios"].get("initial30/kuchera")} for k,v in s["modes"].items()}} for sid,s in report["sites"].items()}
    print(json.dumps({"sites":compact},ensure_ascii=False,allow_nan=False))
    return any(s["state"]=="COMPLETE" for s in report["sites"].values())

def selftest():
    from alp_snowpack import advance
    c=pack.ALBEDO_SCENARIO
    a=pack.refresh_albedo(.75,-5,0,30,c)
    b=pack.refresh_albedo(.75,2,0,30,c)
    assert c["aged"]<=b<a<.75
    assert a<pack.refresh_albedo(.75,-5,5,30,c)<c["fresh"]
    assert pack.refresh_albedo(.7,-5,.1,0,c)==c["fresh"]
    x,f=advance((30.,0.,.1),2,1,0,2,snow_albedo=.75)
    y,g=advance((30.,0.,.1),2,1,0,2,snow_albedo=.85)
    assert f["melt_mm"]>g["melt_mm"]
    assert abs(sum(x[:2])+f["runoff_mm"]-30)<1e-8
    assert abs(sum(y[:2])+g["runoff_mm"]-30)<1e-8
    assert advance((30.,0.,.1),2,1,0,2)==advance((30.,0.,.1),2,1,0,2,snow_albedo=.75)
    print("albedo scenario selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("terrain-pack"))
    p.add_argument("--out",type=Path,default=Path("regional-albedo-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if replay(a.source,a.out) else 2)
