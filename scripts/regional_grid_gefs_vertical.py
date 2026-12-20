#!/usr/bin/env python3
"""GEFS vertical availability pilot. New capture, not a reconstruction of frozen forecasts."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode
import regional_grid_ensemble as ens
import regional_grid_5d as grid
import regional_grid_vertical_bracket as vert

MODEL="ncep_gefs_seamless"
N=31
UTC=dt.timezone.utc
NODES=((42.5,1.5),(42.5,1.75))
LEVELS=(1000,925,850,800,750,700,650,600,500)
FIELDS={"snowfall":"cm","temperature_2m":"°C","relative_humidity_2m":"%",
        "surface_pressure":"hPa",**{f"{v}_{p}hPa":unit for p in LEVELS
        for v,unit in (("temperature","°C"),("relative_humidity","%"),("geopotential_height","m"))}}

def field_audit(row,var,unit,ts,roster):
    h,u=row["hourly"],row["hourly_units"]
    data={};units=set()
    for k,v in h.items():
        m=re.fullmatch(re.escape(var)+r"_member(\d+)(?:_"+MODEL+r")?",k)
        if k in (var,var+"_"+MODEL):mid="base"
        elif m:mid=int(m[1])
        else:continue
        if mid in data or not isinstance(v,list) or len(v)!=len(ts):
            return "INVALID",None
        data[mid]=v;units.add(u.get(k))
    if not data:return "ABSENT",None
    if set(data)!=roster:return "INVALID",None
    if units<={None,"undefined"} and all(x is None for v in data.values() for x in v):
        return "UNSUPPORTED_NULL",None
    if units!={unit}:return "INVALID",None
    return "PRESENT",data

def analyze(row,start,end):
    ts,snow=ens.member_series(row,MODEL,N)
    audit={};data={"snowfall":snow}
    for var,unit in FIELDS.items():
        if var=="snowfall":continue
        state,values=field_audit(row,var,unit,ts,set(snow))
        audit[var]=state
        if values is not None:data[var]=values
    levels=[];unsupported=[];bad=[]
    for p in LEVELS:
        keys=[f"{v}_{p}hPa" for v in ("temperature","relative_humidity","geopotential_height")]
        if all(audit[k]=="PRESENT" for k in keys):levels.append(p)
        elif all(audit[k] in ("ABSENT","UNSUPPORTED_NULL") for k in keys):unsupported.append(p)
        else:bad.append(p)
    report={"field_audit":audit,"active_levels":levels,"unsupported_levels":unsupported,
            "incomplete_levels":bad,"expected_members":N,"state":"UNKNOWN"}
    if bad or any(audit[k]!="PRESENT" for k in ("temperature_2m","relative_humidity_2m","surface_pressure")) or not levels:
        return report
    ix={t:i for i,t in enumerate(ts)}
    dates=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,73)]
    if end-start!=dt.timedelta(hours=72) or any(t not in ix for t in dates):
        report["reason"]="missing 72h axis";return report
    report["heights"]={}
    for z in vert.HEIGHTS:
        counts=Counter();reasons=Counter();dtc=[];dtw=[]
        for mid in sorted(snow,key=str):
            r={"elevation":row["elevation"],"hourly":{"time":ts,**{k:v[mid] for k,v in data.items()}},"hourly_units":FIELDS}
            for t in dates:
                i=ix[t];counts["expected"]+=1
                val,why=vert.local_bracket(r,i,z,levels)
                if val is None:reasons[why]+=1;continue
                counts["resolved"]+=1
                f=vert.fixed(r,i,z,val["p_hpa"])
                if f is not None:
                    counts["paired_fixed_lapse"]+=1
                    dtc.append(val["t_c"]-f[0]);dtw.append(val["tw_c"]-f[1])
        report["heights"][str(z)]={"counts":dict(counts),"unresolved":dict(reasons),
            "local_minus_fixed_t_c":vert.stats(dtc),"local_minus_fixed_tw_c":vert.stats(dtw)}
    report["state"]="DIAGNOSTIC" if any(h["counts"].get("resolved",0) for h in report["heights"].values()) else "NO_RESOLVED_BRACKET"
    return report

def capture(out):
    out.mkdir(parents=True,exist_ok=False)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"schema":"regional-gefs-vertical/1","model":MODEL,"cycle_utc":None,
            "period":[start.isoformat(),end.isoformat()],"nodes":{},"calibrated":False,"operational":False,
            "note":"New provider capture; not matched to original forecast cycle. Local thermodynamics at hypothetical heights only. No local snowfall inference."}
    for lat,lon in NODES:
        rec={"requested_utc":dt.datetime.now(UTC).isoformat(),"state":"UNKNOWN"}
        report["nodes"][f"{lat},{lon}"]=rec
        q=urlencode({"latitude":lat,"longitude":lon,"elevation":"nan","cell_selection":"nearest",
                     "models":MODEL,"hourly":",".join(FIELDS),"timezone":"GMT","forecast_days":5})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q;rec["url"]=url
        try:
            raw=grid.read_with_retry(url,rec)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/f"{lat}-{lon}.json";f.write_bytes(raw)
            rec.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
            row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or abs(lat-loc[0])>1e-4 or abs(lon-loc[1])>1e-4:raise ValueError("native coordinate mismatch")
            rec["location"]=loc
            rec.update(analyze(row,start,end))
        except Exception as exc:rec["error"]=str(exc)
        rec["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
        time.sleep(2)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
    return any("file" in r for r in report["nodes"].values())

def selftest():
    r={"hourly":{"temperature_2m":[1],"temperature_2m_member01":[2]},
       "hourly_units":{"temperature_2m":"°C","temperature_2m_member01":"°C"}}
    assert field_audit(r,"temperature_2m","°C",["x"],{"base",1})[0]=="PRESENT"
    assert field_audit(r,"temperature_2m","°C",["x"],{"base",1,2})[0]=="INVALID"
    assert field_audit(r,"temperature_2m","K",["x"],{"base",1})[0]=="INVALID"
    assert field_audit(r,"temperature_850hPa","°C",["x"],{"base",1})[0]=="ABSENT"
    vert.selftest()
    print("GEFS vertical capability selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-gefs-vertical"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if capture(a.out) else 2)
