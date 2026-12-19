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

def inspect_var(row,var,unit):
    h,u=row.get("hourly",{}),row.get("hourly_units",{})
    keys=[k for k in h if k in (var,var+"_"+pilot.MODEL) or re.fullmatch(
        re.escape(var)+r"_member\d+(?:_"+re.escape(pilot.MODEL)+r")?",k)]
    if not keys:
        return {"state":"ABSENT","series":0}
    units=sorted({str(u.get(k)) for k in keys})
    length=len(h.get("time",[]))
    finite=sum(sum(grid.finite(v) for v in h[k]) for k in keys if isinstance(h[k],list))
    null_only=all(isinstance(h[k],list) and len(h[k])==length and all(v is None for v in h[k]) for k in keys)
    state="UNSUPPORTED_NULL" if null_only and all(u.get(k) in (None,"undefined",unit) for k in keys) else "PRESENT"
    if state=="PRESENT" and (len(keys)!=pilot.N or any(u.get(k)!=unit or not isinstance(h[k],list) or len(h[k])!=length for k in keys)):
        state="INVALID"
    return {"state":state,"series":len(keys),"units":units,"finite_values":finite}

def prepare(row):
    audit={k:inspect_var(row,k,u) for k,u in pilot.FIELDS.items()}
    active=dict(pilot.FIELDS); unavailable=[]
    for p in pilot.LEVELS:
        keys=[f"{v}_{p}hPa" for v in ("temperature","relative_humidity","geopotential_height")]
        states=[audit[k]["state"] for k in keys]
        if all(s in ("ABSENT","UNSUPPORTED_NULL") for s in states):
            unavailable.append(p)
            for k in keys: del active[k]
    bad=[k for k in active if audit[k]["state"]!="PRESENT"]
    return audit,active,unavailable,bad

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
        audit,active,missing,bad=prepare(row)
        result.update(variable_audit=audit,unsupported_levels=missing,invalid_fields=bad,location=rec.get("location"))
        if bad: continue
        try:
            ts,data=slr.parse(row,active)
            original=pilot.LEVELS
            try:
                pilot.LEVELS=tuple(p for p in original if p not in missing)
                d=pilot.diagnose(ts,data,rec["location"],start,end)
            finally: pilot.LEVELS=original
            # Preserve UNKNOWN separately and bound the potential snow share.
            for h in d.get("heights",{}).values():
                lower=[];upper=[]
                for mem in h["members"]:
                    w=mem["native_precip_mm_by_phase"];total=sum(w.values())
                    if mem["missing_precip"] or total<=0: continue
                    if mem["hour_counts"].get("UNKNOWN",0)==sum(mem["hour_counts"].values()): continue
                    lo=100*w.get("nieve",0)/total
                    hi=100*(w.get("nieve",0)+w.get("UNKNOWN",0)+w.get("mixta",0))/total
                    lower.append(lo);upper.append(hi)
                h.pop("conditional_native_snow_mass_fraction",None)
                h["snow_mass_fraction_lower"]=slr.residual.stats(lower) if len(lower)==pilot.N else None
                h["snow_mass_fraction_upper"]=slr.residual.stats(upper) if len(upper)==pilot.N else None
            result.update(d)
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

def selftest():
    assert inspect_var({"hourly":{}}, "temperature_800hPa","°C")["state"]=="ABSENT"
    r={"hourly":{"time":["x"],"temperature_800hPa":[None]},"hourly_units":{"temperature_800hPa":"undefined"}}
    assert inspect_var(r,"temperature_800hPa","°C")["state"]=="UNSUPPORTED_NULL"
    r["hourly"]["temperature_800hPa"]=[1]
    assert inspect_var(r,"temperature_800hPa","°C")["state"]=="INVALID"
    print("phase replay selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("phase"))
    p.add_argument("--out",type=Path,default=Path("regional-phase-replay"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: replay(a.source,a.out)
