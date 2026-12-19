#!/usr/bin/env python3
"""Independent deterministic profile capability probe; no ensemble member pooling."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
import regional_grid_5d as grid
import regional_grid_phase as phase

MODELS=("icon_eu","meteofrance_arome_france")
FIELDS={k:v for k,v in phase.FIELDS.items() if k!="snowfall_water_equivalent"}
UTC=dt.timezone.utc

def normalize(payload,model):
    if payload.get("utc_offset_seconds")!=0: raise ValueError("not UTC")
    h=payload["hourly"];u=payload["hourly_units"];ts=h["time"]
    if not ts or ts!=sorted(set(ts)): raise ValueError("time axis")
    fields={}; units={}; audit={}
    for key,unit in FIELDS.items():
        name=key+"_"+model if key+"_"+model in h else key
        a=h.get(name)
        state="ABSENT"
        if a is not None:
            if not isinstance(a,list) or len(a)!=len(ts): state="INVALID_LENGTH"
            elif all(v is None for v in a): state="ALL_NULL"
            elif u.get(name)!=unit: state="INVALID_UNIT"
            else:
                state="PRESENT";fields[key]=a;units[key]=unit
        audit[key]={"state":state,"unit":u.get(name),"finite_hours":sum(grid.finite(v) for v in a) if isinstance(a,list) else 0}
    levels=[]
    for p in phase.LEVELS:
        keys=[f"{v}_{p}hPa" for v in ("temperature","relative_humidity","geopotential_height")]
        if all(k in fields for k in keys): levels.append(p)
        elif not all(audit[k]["state"] in ("ABSENT","ALL_NULL") for k in keys):
            raise ValueError(f"partial/invalid pressure level {p}")
    for k in ("temperature_2m","relative_humidity_2m","surface_pressure","precipitation"):
        if k not in fields: raise ValueError("missing core field "+k)
    return {"elevation":payload["elevation"],"hourly":{"time":ts,**fields},"hourly_units":units},levels,audit

def summarize(row,levels,start,end):
    ts=row["hourly"]["time"]
    ix={t:i for i,t in enumerate(ts)}
    dates=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,int((end-start).total_seconds()/3600)+1)]
    ids=[ix[t] for t in dates if t in ix]
    results={}
    for z in phase.HEIGHTS:
        counts=Counter();reasons=Counter();glaciation=Counter();wet=known=0;trace=0
        for i in ids:
            kind,reason,pr=phase.classify(row,i,z,levels)
            counts[kind]+=1
            if reason: reasons[reason]+=1
            if pr is not None and pr>=phase.phase.PR_MIN:
                wet+=1;known+=kind!="UNKNOWN"
                nodes,_=phase.profile(row,i,z,levels)
                if nodes:
                    ice=phase.phase.glaciacion(phase.phase.capas_nubosas(nodes),pr)
                    glaciation[ice["estado"]]+=1
            elif pr is not None: trace+=1
        results[str(z)]={"available_hours":len(ids),"wet_hours":wet,"resolved_wet_hours":known,
                         "counts":dict(counts),"reasons":dict(reasons),"glaciation":dict(glaciation),
                         "wet_coverage_pct":round(100*known/wet,2) if wet else None}
    return results

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    acquired=dt.datetime.now(UTC)
    start=(acquired+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=24)
    report={"experimental":True,"cycle_utc":None,"start":start.isoformat(),"end":end.isoformat(),
            "note":"Independent deterministic capabilities, different native nodes and unknown cycles. No transfer of phase to ensemble members. Strict ALP gap retained.","models":{}}
    for model in MODELS:
        report["models"][model]={}
        for lat,lon in phase.NODES:
            key=f"{lat},{lon}"; rec={"state":"UNKNOWN","requested_utc":dt.datetime.now(UTC).isoformat()}
            report["models"][model][key]=rec
            q=urlencode({"latitude":lat,"longitude":lon,"elevation":"nan","cell_selection":"nearest","models":model,
                         "hourly":",".join(FIELDS),"timezone":"GMT","forecast_days":3})
            url="https://api.open-meteo.com/v1/forecast?"+q
            rec["url"]=url
            try:
                raw=grid.read_with_retry(url,rec)
                if len(raw)>20_000_000: raise ValueError("oversized")
                f=out/f"{model}-{lat}-{lon}.json";f.write_bytes(raw)
                rec.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
                p=json.loads(raw)
                loc=[p.get(k) for k in ("latitude","longitude","elevation")]
                if not all(grid.finite(v) for v in loc): raise ValueError("missing location")
                rec["location"]=loc
                # Archive capability details even when core fields are unavailable.
                rec["returned_units"]=p.get("hourly_units",{})
                row,levels,audit=normalize(p,model)
                rec.update(active_levels=levels,variable_audit=audit,heights=summarize(row,levels,start,end))
                rec["state"]="DIAGNOSTIC" if any(h["resolved_wet_hours"] for h in rec["heights"].values()) else "NO_RESOLVED_WET_PHASE"
            except Exception as e: rec["error"]=str(e)
            rec["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
            time.sleep(1)
    grid.write_json(out/"manifest.json",report)
    compact={m:{k:{a:b for a,b in r.items() if a not in ("attempts","url","variable_audit","returned_units")} for k,r in rows.items()} for m,rows in report["models"].items()}
    print(json.dumps({"period":[report["start"],report["end"]],"models":compact},ensure_ascii=False,allow_nan=False))
    return any(r.get("file") for rows in report["models"].values() for r in rows.values())

def selftest():
    h={"time":["2026-12-20T01:00"],"temperature_2m":[-5],"relative_humidity_2m":[100],"surface_pressure":[800],"precipitation":[1]}
    for p,z,t in ((700,2800,-10),(600,3900,-15),(500,5200,-22)):
        h.update({f"temperature_{p}hPa":[t],f"relative_humidity_{p}hPa":[100],f"geopotential_height_{p}hPa":[z]})
    row,levels,audit=normalize({"utc_offset_seconds":0,"elevation":1827,"hourly":h,"hourly_units":FIELDS},"icon_eu")
    assert levels==[700,600,500]
    assert phase.classify(row,0,2000,levels)[0]=="nieve"
    print("deterministic phase selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-deterministic-phase"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
