#!/usr/bin/env python3
"""Frozen Cadí 9 November: bounded observed wind extension, no inferred actual melt."""
import argparse
import json
import math
import statistics
import zipfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from collections import defaultdict,Counter
from geo05_warm_episode_screen import META,DATA,VARIABLES,STATIONS,digest,get,query_url,records,metadata,qc
from geo05_grandvalira_turbulent_interval import turbulent,LS

PIN="3335cec84f118bd45cd8fd5483fa16bc1fcdd615f4c4e2f3b5c6becaefb14ce9"
START=datetime(2026,11,9)
END=START+timedelta(hours=12,minutes=30)
EXTRA={"30":("Velocitat del vent a 10 m (esc.)","m/s",0,100),
       "31":("Direcció de vent 10 m (m. 1)","°",0,360),
       "34":("Pressió atmosfèrica","hPa",200,1100),
       "50":("Ratxa màxima del vent a 10 m","m/s",0,150),
       "59":("Irradiància neta","W/m²",-1000,1500)}
LABELS=tuple(START+timedelta(minutes=30*i) for i in range(25))


def verify_meta(raw):
    rows=records(raw)
    by={}
    for r in rows:
        k=str(r["codi_variable"])
        if k not in EXTRA or k in by or (r["nom_variable"],r["unitat"])!=EXTRA[k][:2]:
            raise ValueError("Unexpected metadata")
        by[k]=r
    if set(by)!=set(EXTRA):
        raise ValueError("Missing metadata")
    return by


def extras(rows,station):
    groups=defaultdict(list)
    for r in rows:
        k=str(r["codi_variable"])
        t=datetime.fromisoformat(r["data_lectura"])
        if k not in EXTRA or t not in LABELS or r["codi_estacio"]!=station or r["codi_base"]!="SH":
            raise ValueError("Unexpected source record")
        groups[t,k].append(r)
    accepted={}
    counts=Counter()
    for (t,k),rs in groups.items():
        if len(rs)!=1 or rs[0].get("codi_estat")!="V":
            counts["rejected_"+k]+=1
            continue
        try:
            v=float(rs[0]["valor_lectura"])
        except (ValueError,TypeError,KeyError):
            counts["rejected_"+k]+=1
            continue
        if not math.isfinite(v) or not EXTRA[k][2]<=v<=EXTRA[k][3]:
            counts["rejected_"+k]+=1
            continue
        accepted.setdefault(t,{})[k]=v
        counts["valid_"+k]+=1
    return accepted,dict(counts)


def frozen(path):
    if digest(path.read_bytes())!=PIN:
        raise ValueError("Frozen archive mismatch")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("CRC mismatch")
        rec=json.loads(z.read("receipt.json"))
        raw=z.read("variables.json")
        if digest(raw)!=rec["metadata_sha256"]:
            raise ValueError("Metadata digest mismatch")
        metadata(raw)
        out={}
        for station in STATIONS:
            c=rec["stations"][station]["chunks"][0]
            raw=z.read(c["file"])
            if digest(raw)!=c["sha256"]:
                raise ValueError("Raw digest mismatch")
            v,_=qc(records(raw),station,datetime.fromisoformat(c["start"]),datetime.fromisoformat(c["end_exclusive"]))
            if not all(set(VARIABLES)<=set(v.get(t,{})) for t in LABELS):
                raise ValueError("Incomplete frozen core")
            out[station]={t:v[t] for t in LABELS}
        return out


def describe(vals):
    return {"count":len(vals),"min":min(vals),"mean":statistics.mean(vals),"max":max(vals)} if vals else None


def analyze(core,extra):
    axis=LABELS[:-1]
    result={"expected_half_hours":24,"fields":{},"scenarios":{},
            "pressure_reference_verified":False,"actual_melt":None}
    for k in EXTRA:
        vals=[extra[t][k] for t in axis if k in extra.get(t,{})]
        result["fields"][k]={"expected":24,"known":len(vals),"summary":None if k=="31" else describe(vals)}
    dirs=[math.radians(extra[t]["31"]) for t in axis if "31" in extra.get(t,{}) and extra[t].get("30",0)>0]
    x=sum(math.cos(d) for d in dirs); y=sum(math.sin(d) for d in dirs)
    resultant=math.hypot(x,y)/len(dirs) if dirs else None
    result["direction"]={"count":len(dirs),"resultant_length":resultant,
                          "circular_mean_deg":math.degrees(math.atan2(y,x))%360 if resultant is not None and resultant>1e-8 else None}
    support=[t for t in axis if "30" in extra.get(t,{}) and core[t]["33"]>0]
    result["paired_wind_thermodynamic_intervals"]=len(support)
    result["net_radiation_observed_j_m2"]=sum(extra[t]["59"]*1800 for t in axis) if result["fields"]["59"]["known"]==24 else None
    # Pressure is a deliberately prescribed sensitivity, never the unverified raw pressure.
    # No interval extrapolation. Turbulent means are paired over the same support.
    for p in (750.,800.,850.):
        for c in (.001,.002,.004):
            h=[];le=[];mass=[]
            for t in support:
                T,RH=core[t]["32"],core[t]["33"]
                g=math.log(RH/100)+17.67*T/(T+243.5)
                td=243.5*g/(17.67-g)
                a,_,m=turbulent(T,min(T,td),p,extra[t]["30"],0.,c)
                h.append(a); le.append((LS-334000)*m); mass.append(m)
            result["scenarios"][f"p={p:g};c={c:g}"]={
                "count":len(support),"H_w_m2":describe(h),"LE_liquid_w_m2":describe(le),
                "H_plus_LE_w_m2":describe([a+b for a,b in zip(h,le)]),
                "integrated_H_plus_LE_j_m2":sum(a+b for a,b in zip(h,le))*1800 if len(support)==24 else None,
                "vapor_kg_m2":sum(mass)*1800 if len(support)==24 else None}
    return result


def run(out,archive,fetch=get):
    core=frozen(archive)
    out.mkdir(parents=True,exist_ok=True)
    codes=",".join(sorted(EXTRA))
    url=query_url(META,f"codi_variable in ({codes})","codi_variable")
    receipt={"schema":"geo05-cadi-wind-pressure/1","operational":False,"source_sha256":PIN,
             "interval_utc":["2026-11-09T00:00:00Z","2026-11-09T12:00:00Z"],
             "metadata_url":url,"stations":{},"actual_melt":None,
             "limitations":["Raw pressure datum not verified; web display reduction to 1500m above 1500m does not establish raw archive reference.",
               "Pressure sensitivity 750/800/850 hPa, C=0.001/0.002/0.004, wet surface at 0 C, neutral bulk formula with mixed reference heights.",
               "No local calibration; no net LW or ground flux inferred; any net radiation observation is site-specific, not isolated snow surface.",
               "Frozen T/RH labels paired exactly with validated V wind data; no full integral unless all 24 intervals available."]}
    stop=False
    try:
        raw=fetch(url)
        (out/"variables.json").write_bytes(raw)
        receipt["metadata_sha256"]=digest(raw)
        verify_meta(raw)
        receipt["metadata_status"]="PASS"
    except (OSError,ValueError,TypeError,KeyError) as e:
        receipt.update(metadata_status="UNKNOWN",metadata_error=type(e).__name__,http_status=getattr(e,"code",None))
        stop=True
    for station in STATIONS:
        item={"status":"UNKNOWN"}
        receipt["stations"][station]=item
        if stop:
            item["status"]="NOT_REQUESTED_AFTER_METADATA_FAILURE_OR_RATE_LIMIT"
            continue
        q=",".join("'"+k+"'" for k in sorted(EXTRA))
        where=(f"codi_estacio='{station}' AND codi_base='SH' AND codi_variable in ({q}) "
               f"AND data_lectura>='{START.isoformat()}' AND data_lectura<'{END.isoformat()}'")
        item["url"]=query_url(DATA,where,"data_lectura,codi_variable,id")
        try:
            raw=fetch(item["url"])
            (out/f"{station}.json").write_bytes(raw)
            item["sha256"]=digest(raw)
            rows=records(raw)
            accepted,counts=extras(rows,station)
            item.update(raw_rows=len(rows),qc=counts,analysis=analyze(core[station],accepted))
            item["status"]="PARTIAL_OR_COMPLETE_CAPTURE" if accepted else "UNKNOWN_NO_VALID_ROWS"
        except (OSError,ValueError,TypeError,KeyError) as e:
            item.update(error=type(e).__name__,http_status=getattr(e,"code",None))
            if getattr(e,"code",None)==429:
                stop=True
    receipt["acquired_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({s:{"status":v["status"],"raw_rows":v.get("raw_rows"),"qc":v.get("qc"),
                         "analysis":v.get("analysis"),"error":v.get("error")} for s,v in receipt["stations"].items()}))
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    p.add_argument("--archive",type=Path,required=True)
    a=p.parse_args()
    run(a.out_dir,a.archive)
