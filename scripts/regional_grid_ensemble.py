#!/usr/bin/env python3
"""Experimental ensemble snow maps. No pooled families or calibrated probabilities."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import time
from urllib.parse import urlencode
import regional_grid_5d as grid

MODELS={"ecmwf_ifs025_ensemble":(51,7),"ncep_gefs_seamless":(31,7),"dwd_icon_eu_eps":(40,5)}
VAR="snowfall"
UTC=dt.timezone.utc

def member_series(r,model,n):
    if r.get("utc_offset_seconds")!=0: raise ValueError("not UTC")
    h=r["hourly"]; u=r["hourly_units"]
    ts=h["time"]
    if not ts or ts!=sorted(set(ts)): raise ValueError("time axis")
    members={}
    for k,v in h.items():
        m=re.fullmatch(r"snowfall_member(\d+)(?:_([a-z0-9_]+))?",k)
        if k in (VAR,VAR+"_"+model): mid="base"
        elif m and m.group(2) in (None,model): mid=int(m.group(1))
        else: continue
        if mid in members or not isinstance(v,list) or len(v)!=len(ts) or u.get(k)!="cm":
            raise ValueError("member series/unit mismatch")
        members[mid]=v
    nums=set(members)-{"base"}
    if len(members)!=n or ("base" in members and 0 in nums) or nums not in (set(range(n)),set(range(1,n+1)),set(range(1,n))):
        raise ValueError("unexpected member roster: "+str(len(members)))
    return ts,members

def quantile(values,q):
    a=sorted(values)
    i=(len(a)-1)*q
    return a[math.floor(i)]+(a[math.ceil(i)]-a[math.floor(i)])*(i%1)

def summarize(ts,members,start,end):
    # Snowfall labels mark end of preceding hour. Use (start,end].
    hours=int((end-start).total_seconds()/3600)
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,hours+1)]
    index={t:i for i,t in enumerate(ts)}
    if any(t not in index for t in expected): return None
    ids=[index[t] for t in expected]
    totals={}
    for k,v in members.items():
        if any(not grid.finite(v[i]) or v[i]<0 for i in ids): return None
        totals[str(k)]=sum(v[i] for i in ids)
    vals=list(totals.values())
    return {"n":len(vals),"p10":round(quantile(vals,.1),2),"p50":round(quantile(vals,.5),2),
            "p90":round(quantile(vals,.9),2),
            **{f"ge{t}_pct":round(100*sum(v>=t for v in vals)/len(vals),2) for t in (10,30,50)},
            "member_totals_cm":totals}

def capture(out):
    out.mkdir(parents=True,exist_ok=True)
    acquired=dt.datetime.now(UTC)
    start=(acquired+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    # Tomorrow UTC onward; no elapsed hours included. Common 72h and optional 120h.
    periods={f"day{i+1}":(start+dt.timedelta(days=i),start+dt.timedelta(days=i+1)) for i in range(5)}
    periods.update(total72h=(start,start+dt.timedelta(days=3)),total120h=(start,start+dt.timedelta(days=5)))
    report={"experimental":True,"cycle_utc":None,"captured_start_utc":acquired.isoformat(),
            "attribution":"Open-Meteo; ECMWF, NOAA/NCEP, DWD",
            "note":"Provider snowfall cm (fixed conversion), native surface; latest API, cycle unknown; full roster required; no pooled families or calibrated probability. Seven API calendar days requested for global families to include final end-hour of 120h window; ICON-EU may have only 72h complete.",
            "periods":{k:[a.isoformat(),b.isoformat()] for k,(a,b) in periods.items()},"points":grid.POINTS,"models":{},"receipts":[]}
    any_valid=False
    for model,(n,horizon) in MODELS.items():
        values={k:[None]*len(grid.POINTS) for k in periods}
        locations=[None]*len(grid.POINTS)
        errors=[]
        for i in range(0,len(grid.POINTS),5):
            batch=grid.POINTS[i:i+5]
            q=urlencode({"latitude":",".join(str(p[0]) for p in batch),"longitude":",".join(str(p[1]) for p in batch),
                         "elevation":",".join("nan" for p in batch),"models":model,"hourly":VAR,
                         "timezone":"GMT","forecast_days":horizon})
            url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q
            rec={"model":model,"start":i,"url":url,"requested_utc":dt.datetime.now(UTC).isoformat()}
            try:
                raw=grid.read_with_retry(url,rec)
                if len(raw)>20_000_000: raise ValueError("response too large")
                name=f"{model}-{i:02}.json"; (out/name).write_bytes(raw)
                rec.update(file=name,sha256=hashlib.sha256(raw).hexdigest())
                data=json.loads(raw)
                if not isinstance(data,list) or len(data)!=len(batch): raise ValueError("batch size")
                for j,r in enumerate(data):
                    try:
                        ts,m=member_series(r,model,n)
                        loc=[r.get(k) for k in ("latitude","longitude","elevation")]
                        if not all(grid.finite(x) for x in loc): raise ValueError("location missing")
                        locations[i+j]=loc
                        for period,(a,b) in periods.items():
                            values[period][i+j]=summarize(ts,m,a,b)
                    except (KeyError,ValueError,TypeError) as e:
                        errors.append({"point":i+j,"error":str(e)})
                rec["status"]="OK"
            except Exception as e:
                rec.update(status="UNKNOWN",error=str(e))
            rec["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
            report["receipts"].append(rec)
            time.sleep(.5)
        coverage={k:sum(v is not None for v in vals) for k,vals in values.items()}
        any_valid|=any(coverage.values())
        report["models"][model]={"expected_members":n,"locations":locations,"errors":errors,"coverage":coverage,"results":values}
        for period,rows in values.items():
            for stat in ("p10","p50","p90","ge10_pct","ge30_pct","ge50_pct"):
                vals=[r[stat] if r else None for r in rows]
                if not any(grid.finite(v) for v in vals): continue
                key=f"snow_{stat}"
                unit="%" if stat.endswith("pct") else "cm"
                bins=(0,10,25,50,75,90,100) if unit=="%" else (0,1,5,10,20,40,70)
                label=(f"Fraccion miembros nieve >= {stat[2:-4]} cm" if unit=="%" else f"Nieve {stat.upper()}")
                grid.SPECS[key]=(label,unit,bins)
                grid.map_svg(out,model,period,key,vals)
    report["state"]="AVAILABLE" if any_valid else "UNKNOWN"
    grid.write_json(out/"manifest.json",report)
    compact={m:{"coverage":v["coverage"],"errors":v["errors"][:3],"unique_locations":len({tuple(l[:2]) for l in v["locations"] if l})} for m,v in report["models"].items()}
    print(json.dumps({"periods":report["periods"],"models":compact,"state":report["state"]}))
    return any_valid

def selftest():
    a=dt.datetime(2026,12,20,tzinfo=UTC);b=a+dt.timedelta(hours=3)
    ts=[(a+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(4)]
    m={0:[100,0,10,0],1:[100,10,0,0],2:[100,0,0,10]}
    r=summarize(ts,m,a,b)
    assert r["p50"]==10 and r["ge10_pct"]==100 and r["ge30_pct"]==0
    assert summarize(ts[:-1],m,a,b) is None
    m[2][-1]=None
    assert summarize(ts,m,a,b) is None
    assert quantile([0,10],.1)==1
    r={"utc_offset_seconds":0,"hourly":{"time":ts,"snowfall":[0]*4,"snowfall_member01":[1]*4},
       "hourly_units":{"snowfall":"cm","snowfall_member01":"cm"}}
    assert len(member_series(r,"x",2)[1])==2
    try: member_series(r,"x",3)
    except ValueError: pass
    else: raise AssertionError("incomplete roster accepted")
    print("ensemble selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-ensemble-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: raise SystemExit(0 if capture(a.out) else 2)
