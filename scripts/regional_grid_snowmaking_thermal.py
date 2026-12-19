#!/usr/bin/env python3
"""Paired thermal snowmaking-window sensitivity on archived ECMWF and GEFS profiles."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import regional_grid_vertical_bracket as vert
import regional_grid_gefs_vertical as gefs
import regional_grid_phase as phase
import regional_grid_slr as slr
import regional_grid_ensemble as ens

THRESHOLDS=(-2.,-4.)
UTC=dt.timezone.utc

def longest(flags):
    best=cur=0
    for v in flags:
        cur=cur+1 if v else 0
        best=max(best,cur)
    return best

def summarize(pairs,expected_members,expected_hours=72):
    complete=[p for p in pairs if len(p)==expected_hours and all(v is not None for v in p)]
    report={"expected_members":expected_members,"complete_paired_members":len(complete),
            "expected_samples":expected_members*expected_hours,
            "paired_samples":sum(v is not None for p in pairs for v in p),"thresholds":{}}
    for t in THRESHOLDS:
        a=[];b=[];la=[];lb=[];added=[];lost=[]
        for p in complete:
            x=[u<=t for u,v in p];y=[v<=t for u,v in p]
            a.append(sum(x));b.append(sum(y));la.append(longest(x));lb.append(longest(y))
            added.append(sum(u and not v for u,v in zip(x,y)))
            lost.append(sum(v and not u for u,v in zip(x,y)))
        full=len(complete)==expected_members
        report["thresholds"][str(t)]={"state":"COMPLETE" if full else "UNKNOWN_INCOMPLETE_ROSTER",
            "local_hours":vert.stats(a) if full else None,"fixed_hours":vert.stats(b) if full else None,
            "paired_hours_delta":vert.stats([x-y for x,y in zip(a,b)]) if full else None,
            "local_longest_run_samples":vert.stats(la) if full else None,"fixed_longest_run_samples":vert.stats(lb) if full else None,
            "local_only_samples":sum(added) if full else None,"fixed_only_samples":sum(lost) if full else None}
    return report

def parse(row,model):
    if model==phase.MODEL:
        audit,active,missing,bad=phase.prepare(row)
        if bad:raise ValueError("invalid ECMWF fields: "+str(bad))
        ts,data=slr.parse(row,active)
        return ts,data,active,tuple(p for p in phase.LEVELS if p not in missing),phase.N
    if model!=gefs.MODEL:raise ValueError("unexpected model")
    ts,snow=ens.member_series(row,gefs.MODEL,gefs.N);data={"snowfall":snow};audit={}
    for var,unit in gefs.FIELDS.items():
        if var=="snowfall":continue
        state,values=gefs.field_audit(row,var,unit,ts,set(snow));audit[var]=state
        if values is not None:data[var]=values
    levels=[]
    for p in gefs.LEVELS:
        keys=[f"{v}_{p}hPa" for v in ("temperature","relative_humidity","geopotential_height")]
        if all(audit[k]=="PRESENT" for k in keys):levels.append(p)
        elif not all(audit[k] in ("ABSENT","UNSUPPORTED_NULL") for k in keys):raise ValueError("incomplete GEFS level")
    if any(audit[k]!="PRESENT" for k in ("temperature_2m","relative_humidity_2m","surface_pressure")) or not levels:
        raise ValueError("missing GEFS thermodynamics")
    return ts,data,gefs.FIELDS,levels,gefs.N

def analyze(row,model,start,end):
    ts,data,units,levels,n=parse(row,model)
    if end-start!=dt.timedelta(hours=72):raise ValueError("unexpected window")
    dates=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,73)]
    ix={t:i for i,t in enumerate(ts)}
    if any(t not in ix for t in dates):raise ValueError("missing hour")
    result={}
    for z in vert.HEIGHTS:
        pairs=[];reasons=Counter()
        for mid in sorted(data["snowfall"],key=str):
            r={"elevation":row["elevation"],"hourly":{"time":ts,**{k:v[mid] for k,v in data.items()}},"hourly_units":units}
            values=[]
            for t in dates:
                i=ix[t];v,why=vert.local_bracket(r,i,z,levels)
                if v is None:values.append(None);reasons[why]+=1;continue
                f=vert.fixed(r,i,z,v["p_hpa"])
                if f is None:values.append(None);reasons["FIXED_COMPARATOR_MISSING"]+=1;continue
                values.append((v["tw_c"],f[1]))
            pairs.append(values)
        result[str(z)]={**summarize(pairs,n),"unresolved":dict(reasons)}
    return {"active_levels":levels,"heights":result}

def replay(src,model):
    raw=(src/"manifest.json").read_bytes();m=json.loads(raw)
    period=m["period"] if model==gefs.MODEL else [m["start"],m["end"]]
    start,end=map(dt.datetime.fromisoformat,period)
    if start.utcoffset()!=dt.timedelta(0) or end.utcoffset()!=dt.timedelta(0):raise ValueError("UTC required")
    report={"model":model,"source_manifest_sha256":hashlib.sha256(raw).hexdigest(),"period":period,"nodes":{}}
    for key,r in m["nodes"].items():
        if not r.get("file"):continue
        if Path(r["file"]).name!=r["file"]:raise ValueError("unsafe filename")
        b=(src/r["file"]).read_bytes()
        if hashlib.sha256(b).hexdigest()!=r["sha256"]:raise ValueError("source digest mismatch")
        row=json.loads(b);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=r["location"]:raise ValueError("source location mismatch")
        report["nodes"][key]={"native_location":loc,**analyze(row,model,start,end)}
    return report

def main(ecmwf,gefs_src,out):
    report={"schema":"regional-snowmaking-thermal-sensitivity/1","models":[replay(ecmwf,phase.MODEL),replay(gefs_src,gefs.MODEL)],
            "calibrated":False,"operational":False,
            "note":"Paired end-of-hour thermodynamic samples, not measured continuous operating windows. Complete member roster required for all quantiles. No wind, water, energy, precipitation or machine constraints. Separate provider acquisitions, unknown cycles, no pooled ensemble or skill comparison."}
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    for model in report["models"]:
        compact={k:{z:{"complete":h["complete_paired_members"],"thresholds":h["thresholds"]} for z,h in n["heights"].items() if z in ("1901","2250","2681")} for k,n in model["nodes"].items()}
        print(json.dumps({"model":model["model"],"nodes":compact},ensure_ascii=False,allow_nan=False))

def selftest():
    assert longest([True,True,False,True])==2
    s=summarize([[(-3.,-1.),(-5.,-5.),(0.,-3.)]],1,3)
    r=s["thresholds"]["-2.0"]
    assert r["paired_hours_delta"]["p50"]==0 and r["local_only_samples"]==1 and r["fixed_only_samples"]==1
    assert summarize([[None]],1,1)["thresholds"]["-2.0"]["local_hours"] is None
    print("Thermal snowmaking sensitivity selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--ecmwf",type=Path,default=Path("ecmwf"))
    p.add_argument("--gefs",type=Path,default=Path("gefs"))
    p.add_argument("--out",type=Path,default=Path("regional-snowmaking-thermal"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:main(a.ecmwf,a.gefs,a.out)
