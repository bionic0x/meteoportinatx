#!/usr/bin/env python3
"""Same-response ensemble thermal/wind sensitivity at a native column."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
import regional_grid_snowmaking_thermal as thermal
import regional_grid_vertical_bracket as vert
import regional_grid_phase as phase
import regional_grid_gefs_vertical as gefs
import regional_grid_slr as slr
import regional_grid_5d as grid

UTC=dt.timezone.utc
NODE=(42.5,1.5)
WIND={"wind_speed_10m":"km/h","wind_gusts_10m":"km/h"}
# Illustrative sensitivities, NOT equipment-certified limits.
SCENARIOS=((5.,10.),(8.,15.),(12.,20.))

def summarize(members,n,hours=72):
    complete=[r for r in members if len(r)==hours and all(v is not None for v in r)]
    out={"complete_paired_members":len(complete),"expected_members":n,
         "paired_samples":sum(v is not None for r in members for v in r),"thresholds":{}}
    for t in thermal.THRESHOLDS:
        rows={}
        for speed,gust in SCENARIOS:
            vals=[]
            for r in complete:
                local=[v[0]<=t for v in r]
                fixed=[v[1]<=t for v in r]
                w=[v[2]<=speed and v[3]<=gust for v in r]
                a=[x and y for x,y in zip(local,w)]
                b=[x and y for x,y in zip(fixed,w)]
                vals.append((sum(local),sum(fixed),sum(a),sum(b),sum(local)-sum(a),
                             thermal.longest(a),thermal.longest(b),sum(a)-sum(b)))
            names=("thermal_local_samples","thermal_fixed_samples","joint_local_samples","joint_fixed_samples",
                   "wind_excluded_local_samples","joint_local_longest","joint_fixed_longest","joint_local_minus_fixed")
            rows[f"{speed:g}/{gust:g}"]={"max_mean_ms":speed,"max_gust_ms":gust,
                "state":"COMPLETE" if len(complete)==n else "UNKNOWN_INCOMPLETE_ROSTER",
                **{k:vert.stats([v[i] for v in vals]) if len(complete)==n else None for i,k in enumerate(names)}}
        out["thresholds"][str(t)]=rows
    return out

def analyze(row,model,start,end):
    ts,data,units,levels,n=thermal.parse(row,model)
    if model==phase.MODEL:
        ts2,wd=slr.parse(row,{"snowfall":"cm",**WIND})
        if ts2!=ts:raise ValueError("wind time mismatch")
    else:
        wd={}
        for k,u in WIND.items():
            state,values=gefs.field_audit(row,k,u,ts,set(data["snowfall"]))
            if state!="PRESENT":raise ValueError(f"{k}: {state}")
            wd[k]=values
    if any(set(wd[k])!=set(data["snowfall"]) for k in WIND):raise ValueError("wind member mismatch")
    dates=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,73)]
    ix={t:i for i,t in enumerate(ts)}
    if end-start!=dt.timedelta(hours=72) or any(t not in ix for t in dates):raise ValueError("72h axis")
    result={}
    for z in vert.HEIGHTS:
        members=[];reasons=Counter()
        for mid in sorted(data["snowfall"],key=str):
            r={"elevation":row["elevation"],"hourly":{"time":ts,**{k:v[mid] for k,v in data.items()}},"hourly_units":units}
            values=[]
            for t in dates:
                i=ix[t];v,why=vert.local_bracket(r,i,z,levels)
                if v is None:values.append(None);reasons[why]+=1;continue
                f=vert.fixed(r,i,z,v["p_hpa"])
                speed,gust=(wd[k][mid][i] for k in WIND)
                if f is None or not all(grid.finite(x) and 0<=x<=300 for x in (speed,gust)):
                    values.append(None);reasons["INVALID_COMPARATOR_OR_WIND"]+=1;continue
                values.append((v["tw_c"],f[1],speed/3.6,gust/3.6))
            members.append(values)
        result[str(z)]={**summarize(members,n),"unresolved":dict(reasons)}
    return {"state":"DIAGNOSTIC" if any(h["complete_paired_members"]==n for h in result.values()) else "NO_COMPLETE_ROSTER",
            "active_levels":levels,"heights":result}

def main(out):
    out.mkdir(parents=True,exist_ok=False)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"schema":"regional-snowmaking-wind-sensitivity/1","period":[start.isoformat(),end.isoformat()],
            "cycle_utc":None,"calibrated":False,"operational":False,"models":{},
            "note":"New independent captures. Each model pairs native 10m wind speed sample and preceding-hour gust with end-hour target-height Tw from the same response and member. Wind is NOT target-height wind; limits are illustrative only. No machine, hydraulic, energy or continuous operation inference."}
    for model,fields in ((phase.MODEL,phase.FIELDS),(gefs.MODEL,gefs.FIELDS)):
        rec={"state":"UNKNOWN","requested_at":dt.datetime.now(UTC).isoformat()}
        report["models"][model]=rec
        q=urlencode({"latitude":NODE[0],"longitude":NODE[1],"elevation":"nan","cell_selection":"nearest",
                     "models":model,"hourly":",".join({**fields,**WIND}),"timezone":"GMT","forecast_days":5,"wind_speed_unit":"kmh"})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q;rec["url"]=url
        try:
            raw=grid.read_with_retry(url,rec)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/(model+".json");f.write_bytes(raw)
            rec.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
            row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or any(abs(a-b)>1e-4 for a,b in zip(NODE,loc)):raise ValueError("native node mismatch")
            rec["location"]=loc
            rec.update(analyze(row,model,start,end))
        except Exception as exc:rec["error"]=str(exc)
        rec["retrieved_at"]=dt.datetime.now(UTC).isoformat()
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    for m,r in report["models"].items():
        compact={k:v for k,v in r.items() if k not in ("heights","url","attempts")}
        compact["heights"]={z:h for z,h in r.get("heights",{}).items() if z in ("1901","2250","2681")}
        print(json.dumps({"model":m,**compact},ensure_ascii=False,allow_nan=False))
    return any(r.get("file") for r in report["models"].values())

def selftest():
    s=summarize([[(-5,-5,4,9),(-5,-3,6,9),(-5,-5,4,11)]],1,3)
    r=s["thresholds"]["-4.0"]["5/10"]
    assert r["joint_local_samples"]["p50"]==1 and r["wind_excluded_local_samples"]["p50"]==2
    assert r["joint_fixed_samples"]["p50"]==1
    assert summarize([[None]],1,1)["thresholds"]["-2.0"]["5/10"]["joint_local_samples"] is None
    print("Joint thermal wind sensitivity selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-snowmaking-wind"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
