#!/usr/bin/env python3
"""Replay ECMWF profiles: local thermodynamic bracket vs strict full-column QC.
No precipitation redistribution or station snowfall prediction.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import regional_grid_phase as phase
import regional_grid_slr as slr
from alp_microclimate import column,interpolate,dew,MAX_GAP
from weather_core import wet_bulb_psychro

HEIGHTS=(1901,2080,2250,2271,2402,2446,2470,2510,2681)
LAPSE=-.0065

def local_bracket(row,i,z,levels):
    h=row["hourly"];zs=row["elevation"]+2
    ps=h["surface_pressure"][i]
    if z<zs:return None,"BELOW_MODEL_SURFACE"
    if not phase.grid.finite(ps) or not 500<ps<=1100:return None,"SURFACE_PRESSURE"
    points=column(row,phase.MODEL,i)
    if not points:return None,"NO_MONOTONIC_COLUMN"
    expected=["surface"]+[str(p) for p in levels if p<ps]
    by={p[4]:p for p in points}
    # A missing remote level must not invalidate an otherwise complete adjacent bracket.
    # But never interpolate across an absent level or outside the model column.
    for a,b in zip(expected,expected[1:]):
        if a not in by or b not in by:continue
        lo,hi=by[a],by[b]
        if lo[0]<=z<=hi[0]:
            v=interpolate([lo,hi],z,max_gap=MAX_GAP)
            return (v,None) if v is not None else (None,"VERTICAL_GAP")
    for p in points:
        if p[0]==z and p[4] in expected:return interpolate([p],z),None
    return None,"MISSING_ADJACENT_BRACKET"

def fixed(row,i,z,pressure):
    h=row["hourly"];t=h["temperature_2m"][i];rh=h["relative_humidity_2m"][i]
    if not phase.grid.finite(t):return None
    t+=LAPSE*(z-row["elevation"]-2)
    td=dew(t,rh)
    if td is None:return None
    tw=wet_bulb_psychro(t,td,pressure)
    return (t,tw) if phase.grid.finite(tw) else None

def stats(v):
    return slr.residual.stats(v) if v else None

def diagnose(payload,loc,start,end):
    audit,active,missing,bad=phase.prepare(payload)
    if bad:return {"state":"INVALID_FIELDS","invalid_fields":bad}
    ts,data=slr.parse(payload,active)
    levels=tuple(p for p in phase.LEVELS if p not in missing)
    ids=[i for i,t in enumerate(ts) if start<dt.datetime.fromisoformat(t).replace(tzinfo=dt.timezone.utc)<=end]
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,73)]
    if [ts[i] for i in ids]!=expected:raise ValueError("incomplete 72h axis")
    result={}
    for z in HEIGHTS:
        reasons=Counter();counts=Counter();diff_t=[];diff_tw=[];lapses=[];crossings=Counter()
        for mid in sorted(data["snowfall"],key=str):
            row={"elevation":loc[2],"hourly":{"time":ts,**{k:v[mid] for k,v in data.items()}},"hourly_units":active}
            for i in ids:
                counts["expected"]+=1
                v,reason=local_bracket(row,i,z,levels)
                full,_=phase.profile(row,i,z,levels)
                if full is not None:counts["full_profile"]+=1
                if v is None:
                    reasons[reason]+=1
                    if full is not None:raise ValueError("valid full profile absent from local bracket")
                    continue
                counts["local_bracket"]+=1
                if full is None:counts["local_only"]+=1
                if v["lapse_c_km"] is not None:lapses.append(v["lapse_c_km"])
                f=fixed(row,i,z,v["p_hpa"])
                if f is None:continue
                counts["paired_fixed_lapse"]+=1
                diff_t.append(v["t_c"]-f[0]);diff_tw.append(v["tw_c"]-f[1])
                for threshold in (0,-2,-4):
                    if (v["tw_c"]<=threshold)!=(f[1]<=threshold):crossings[str(threshold)]+=1
        result[str(z)]={"counts":dict(counts),"unresolved":dict(reasons),
                        "local_minus_fixed_t_c":stats(diff_t),"local_minus_fixed_tw_c":stats(diff_tw),
                        "local_lapse_c_km":stats(lapses),"tw_threshold_disagreements":dict(crossings)}
    return {"state":"DIAGNOSTIC","unsupported_levels":missing,"heights":result}

def run(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    start,end=map(dt.datetime.fromisoformat,(m["start"],m["end"]))
    report={"schema":"regional-vertical-bracket/1","model":phase.MODEL,
            "source_manifest_sha256":hashlib.sha256(mr).hexdigest(),
            "period":[start.isoformat(),end.isoformat()],"max_gap_m":MAX_GAP,
            "fixed_lapse_c_km":LAPSE*1000,"nodes":{},"calibrated":False,"operational":False,
            "note":"Hypothetical target elevations over native archived ECMWF columns. Fixed lapse assumes constant surface RH and uses interpolated pressure for paired Tw diagnostic. No full-column hydrometeor phase claim from local bracket alone. Not a new forecast or station-specific correction."}
    for key,r in m["nodes"].items():
        if not r.get("file"):continue
        if Path(r["file"]).name!=r["file"]:raise ValueError("invalid filename")
        raw=(src/r["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=r["sha256"]:raise ValueError("hash mismatch")
        p=json.loads(raw);loc=[p.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=r["location"]:raise ValueError("location mismatch")
        report["nodes"][key]={"native_location":loc,**diagnose(p,loc,start,end)}
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))

def selftest():
    h={"time":["2026-12-20T01:00"],"temperature_2m":[-3],"relative_humidity_2m":[90],"surface_pressure":[800]}
    for p,z,t in ((700,2800,-8),(600,3900,-15),(500,5200,-22)):
        h.update({f"temperature_{p}hPa":[t],f"relative_humidity_{p}hPa":[90],f"geopotential_height_{p}hPa":[z]})
    row={"elevation":1800,"hourly":h,"hourly_units":phase.FIELDS}
    levels=(1000,925,850,700,600,500)
    v,_=local_bracket(row,0,2000,levels)
    assert v is not None and v["t_c"]<-3
    h["temperature_500hPa"]=[None]
    assert local_bracket(row,0,2000,levels)[0] is not None
    assert phase.profile(row,0,2000,levels)[0] is None
    h["temperature_700hPa"]=[None]
    assert local_bracket(row,0,2000,levels)[0] is None
    assert local_bracket(row,0,1500,levels)[1]=="BELOW_MODEL_SURFACE"
    print("Local vertical bracket selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("phase"))
    p.add_argument("--out",type=Path,default=Path("regional-vertical-bracket"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.source,a.out)
