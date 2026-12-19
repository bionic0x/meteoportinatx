#!/usr/bin/env python3
"""Replay rejected phase capture; distinguish absent pressure levels from bad data."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import regional_grid_phase as pilot
import regional_grid_slr as slr
import regional_grid_5d as grid

def replay(src,out):
    m=json.loads((src/"manifest.json").read_text())
    start,end=map(dt.datetime.fromisoformat,(m["start"],m["end"]))
    report={"experimental":True,"source_manifest_sha256":hashlib.sha256((src/"manifest.json").read_bytes()).hexdigest(),
            "period":[m["start"],m["end"]],"nodes":{},"note":"Only wholly absent/null pressure levels excluded; strict ALP 1500m gap retained; no reclassification of unknown mass."}
    for key,rec in m["nodes"].items():
        result={"state":"UNKNOWN"}
        report["nodes"][key]=result
        if not rec.get("file"): continue
        if Path(rec["file"]).name!=rec["file"]: raise ValueError("invalid path")
        raw=(src/rec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=rec["sha256"]: raise ValueError("hash mismatch")
        row=json.loads(raw)
        result["location"]=rec.get("location")
        try:
            if not isinstance(result["location"],list) or len(result["location"])!=3 or result["location"]!=[row.get(k) for k in ("latitude","longitude","elevation")]:
                raise ValueError("archive location mismatch")
            result.update(pilot.analyze_payload(row,result["location"],start,end))
        except Exception as e:
            result["error"]=str(e)
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    compact={}
    for k,r in report["nodes"].items():
        compact[k]={a:b for a,b in r.items() if a not in ("heights","variable_audit")}
        compact[k]["variable_audit"]={a:b for a,b in r.get("variable_audit",{}).items() if b["state"]!="PRESENT"}
        if "heights" in r:
            compact[k]["heights"]={z:{a:b for a,b in h.items() if a!="members"} for z,h in r["heights"].items()}
    print(json.dumps({"nodes":compact},ensure_ascii=False,allow_nan=False))
    if not any(r["state"]=="DIAGNOSTIC" for r in report["nodes"].values()):
        raise ValueError("no resolved wet phase at any node")

def selftest():
    pilot.selftest()
    var="temperature_800hPa"
    assert pilot.inspect_var({"hourly":{}},var,"°C")["state"]=="ABSENT"
    keys=[var]+[f"{var}_member{i:02d}" for i in range(1,51)]
    r={"hourly":{"time":["x"],**{k:[None] for k in keys}},"hourly_units":{k:"undefined" for k in keys}}
    assert pilot.inspect_var(r,var,"°C")["state"]=="UNSUPPORTED_NULL"
    r["hourly"][var]=[1]
    assert pilot.inspect_var(r,var,"°C")["state"]=="INVALID"
    print("phase replay selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("phase"))
    p.add_argument("--out",type=Path,default=Path("regional-phase-replay"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: replay(a.source,a.out)
