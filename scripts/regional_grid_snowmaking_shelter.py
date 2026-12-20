#!/usr/bin/env python3
"""Replay joint thermal/wind evidence under hypothetical shelter multipliers.

Do not assign classes to actual equipment or treat Sx as a measured wind speed.
"""
import argparse
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import regional_grid_snowmaking_wind as wind
from relieve_prevision import K_ABRIGO

SOURCE_RUN=50504895851
SCENARIOS=tuple(sorted(K_ABRIGO.items(),key=lambda x:-x[1]))

def sha(b):return hashlib.sha256(b).hexdigest()

def scale(row,model,k):
    if not 0<k<=1:raise ValueError("invalid shelter multiplier")
    r=copy.deepcopy(row)
    for var,unit in wind.WIND.items():
        matched=0
        pattern=re.compile(re.escape(var)+r"_member\d+(?:_"+re.escape(model)+r")?")
        for name,values in r["hourly"].items():
            if name not in (var,var+"_"+model) and not pattern.fullmatch(name):continue
            if r["hourly_units"].get(name)!=unit:raise ValueError("unexpected wind unit")
            if not isinstance(values,list):raise ValueError("invalid wind series")
            if any(v is not None and (not wind.grid.finite(v) or not 0<=v<=300) for v in values):
                raise ValueError("invalid native wind sample")
            r["hourly"][name]=[v*k if v is not None else None for v in values]
            matched+=1
        if not matched:raise ValueError("missing wind field")
    return r

def check(a,b):
    # Smaller k cannot remove a valid hour or shorten any contiguous run.
    if a["active_levels"]!=b["active_levels"]:raise ValueError("profile changed")
    for z,h in a["heights"].items():
        other=b["heights"][z]
        if h["complete_paired_members"]!=other["complete_paired_members"] or h["paired_samples"]!=other["paired_samples"]:
            raise ValueError("sample coverage changed")
        for t,rs in h["thresholds"].items():
            for s,x in rs.items():
                y=other["thresholds"][t][s]
                if x["state"]!=y["state"]:raise ValueError("state changed")
                for f in ("thermal_local_samples","thermal_fixed_samples"):
                    if x[f]!=y[f]:raise ValueError("thermal baseline changed")
                if x["state"]!="COMPLETE":continue
                for f in ("joint_local_samples","joint_fixed_samples","joint_local_longest","joint_fixed_longest"):
                    for q in ("p10","p50","p90"):
                        if y[f][q]<x[f][q]:raise ValueError("non-monotonic shelter result")

def run(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-snowmaking-wind-sensitivity/1":raise ValueError("source schema")
    a,b=map(dt.datetime.fromisoformat,m["period"])
    if any(t.utcoffset()!=dt.timedelta(0) for t in (a,b)):raise ValueError("UTC required")
    report={"schema":"regional-snowmaking-shelter/1","source_run":SOURCE_RUN,
            "source_manifest_sha256":sha(mr),"period":m["period"],
            "multipliers":dict(SCENARIOS),"models":{},"calibrated":False,"operational":False,
            "note":"Illustrative uniform multipliers to native 10m speed and gust; not a local wind model. Existing K_ABRIGO values were hypotheses for wind at 700 hPa, not calibrated gust attenuation. No direction in archived source, no assignment to actual terrain/cannons, no equipment operation or production inference."}
    for model,r in m["models"].items():
        if r["state"]!="DIAGNOSTIC" or not r.get("file"):continue
        if Path(r["file"]).name!=r["file"]:raise ValueError("unsafe filename")
        raw=(src/r["file"]).read_bytes()
        if sha(raw)!=r["sha256"]:raise ValueError("source digest mismatch")
        row=json.loads(raw)
        if [row.get(k) for k in ("latitude","longitude","elevation")]!=r["location"]:raise ValueError("native location mismatch")
        scenarios={}
        baseline=wind.analyze(row,model,a,b)
        if baseline["heights"]!=r["heights"]:raise ValueError("baseline replay mismatch")
        prior=baseline
        for label,k in SCENARIOS:
            result=baseline if k==1 else wind.analyze(scale(row,model,k),model,a,b)
            check(prior,result)
            scenarios[label]=result
            prior=result
        report["models"][model]={"native_location":r["location"],"source_sha256":r["sha256"],"scenarios":scenarios}
    if not report["models"]:raise ValueError("no diagnostic source")
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    for model,r in report["models"].items():
        compact={}
        for name,s in r["scenarios"].items():
            compact[name]={z:{t:{k:{"joint_p50":v["joint_local_samples"]["p50"] if v["joint_local_samples"] else None,
                                   "longest_p50":v["joint_local_longest"]["p50"] if v["joint_local_longest"] else None}
                             for k,v in rs.items()} for t,rs in h["thresholds"].items()}
                          for z,h in s["heights"].items() if z in ("1901","2250","2681")}
        print(json.dumps({"model":model,"scenarios":compact},ensure_ascii=False,allow_nan=False))

def selftest():
    assert dict(SCENARIOS)=={"expuesto":1.0,"intermedio":0.8,"abrigado":0.6}
    row={"hourly":{"wind_speed_10m":[36.,None],"wind_gusts_10m":[72.,None],"temperature_2m":[-2.,-3.]},
         "hourly_units":{"wind_speed_10m":"km/h","wind_gusts_10m":"km/h"}}
    r=scale(row,wind.phase.MODEL,.5)
    assert r["hourly"]["wind_speed_10m"]==[18.,None]
    assert r["hourly"]["wind_gusts_10m"]==[36.,None]
    assert r["hourly"]["temperature_2m"]==row["hourly"]["temperature_2m"]
    assert row["hourly"]["wind_speed_10m"]==[36.,None]
    wind.selftest()
    print("Shelter scenario selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("wind"))
    p.add_argument("--out",type=Path,default=Path("regional-snowmaking-shelter"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.source,a.out)
