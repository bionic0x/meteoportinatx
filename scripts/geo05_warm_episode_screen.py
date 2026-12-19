#!/usr/bin/env python3
"""Frozen half-hour XEMA candidate screening, not melt or rain verification."""
import argparse
import hashlib
import json
import math
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE="https://analisi.transparenciacatalunya.cat/resource/"
DATA="nzvn-apee.json"
META="4fb2-n3yi.json"
STATIONS={"Z3":"Malniu","Z9":"Cadí Nord - Prat d'Aguiló"}
VARIABLES={"32":("Temperatura","°C",-70,50),
           "33":("Humitat relativa","%",0,100),
           "35":("Precipitació","mm",0,200),
           "36":("Irradiància solar global","W/m²",0,1500),
           "38":("Gruix de neu a terra","cm",0,1000)}
START=datetime(2026,12,5)
END=datetime(2026,12,19)
HALF=timedelta(minutes=30)
LIMIT=5000
MAX_BYTES=4*1024*1024


def digest(b):
    return hashlib.sha256(b).hexdigest()


def query_url(dataset,where,order):
    return BASE+dataset+"?"+urllib.parse.urlencode({"$where":where,"$order":order,"$limit":LIMIT})


def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO05-research/0.1","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=40) as resp:
        b=resp.read(MAX_BYTES+1)
    if len(b)>MAX_BYTES:
        raise ValueError("Oversize capture")
    return b


def records(raw):
    a=json.loads(raw)
    if not isinstance(a,list) or len(a)>=LIMIT:
        raise ValueError("Unexpected or potentially truncated capture")
    return a


def metadata(raw):
    rows=records(raw)
    selected={}
    for r in rows:
        k=str(r["codi_variable"])
        if k not in VARIABLES or k in selected:
            raise ValueError("Metadata identity or duplicate")
        name,unit=VARIABLES[k][:2]
        if r["nom_variable"]!=name or r["unitat"]!=unit:
            raise ValueError("Variable metadata mismatch: "+k)
        selected[k]=r
    if set(selected)!=set(VARIABLES):
        raise ValueError("Incomplete metadata")
    return selected


def qc(rows,station,start=START,end=END):
    groups=defaultdict(list)
    counts=Counter()
    for r in rows:
        k=str(r["codi_variable"])
        if r["codi_estacio"]!=station or k not in VARIABLES or r["codi_base"]!="SH":
            raise ValueError("Unexpected station, variable or base")
        t=datetime.fromisoformat(r["data_lectura"])
        if t.tzinfo is not None or not start<=t<end or t.minute not in (0,30) or t.second or t.microsecond:
            raise ValueError("Unexpected source label")
        groups[t,k].append(r)
    accepted={}
    for (t,k),rs in groups.items():
        if len(rs)!=1:
            counts["duplicate_keys"]+=1
            continue
        r=rs[0]
        if r.get("codi_estat")!="V":
            counts["invalid_status"]+=1
            continue
        try:
            v=float(r["valor_lectura"])
        except (ValueError,TypeError,KeyError):
            counts["invalid_value"]+=1
            continue
        low,high=VARIABLES[k][2:]
        if not math.isfinite(v) or not low<=v<=high:
            counts["invalid_value"]+=1
            continue
        accepted.setdefault(t,{})[k]=v*10 if k=="38" else v
        counts["valid_"+k]+=1
    return accepted,dict(counts)


def screen(data,start=START,end=END):
    """Fixed 12 h window, every UTC hour; no selection on modeled melt."""
    candidates=[]
    counts=Counter()
    t=start
    while t+24*HALF<end:
        counts["windows_expected"]+=1
        labels=[t+i*HALF for i in range(25)]
        rows=[data.get(k,{}) for k in labels]
        # All core variables at all labels. Radiation optional, never filled.
        if not all(all(k in r for k in ("32","33","35","38")) for r in rows):
            counts["windows_missing_core"]+=1
            t+=timedelta(hours=1)
            continue
        counts["windows_complete"]+=1
        d0,d1=rows[0]["38"],rows[-1]["38"]
        warm=sum(r["32"]>=2 for r in rows[1:-1])
        drop=d0-d1
        if d0>=50 and drop>=20 and warm>=4:
            # Exclude first/last interval labels because timestamp anchoring is
            # not independently established by this capture.
            inner=rows[1:-1]
            p=sum(r["35"] for r in inner)
            warm_p=sum(r["35"] for r in inner if r["32"]>=2)
            tag="WARM_WET_DEPTH_DECLINE" if warm_p>=1 else "WARM_DEPTH_DECLINE"
            candidates.append({"start_label":t.isoformat(),"end_label":labels[-1].isoformat(),
                "classification":tag,"start_depth_mm":d0,"end_depth_mm":d1,"depth_decline_mm":drop,
                "warm_interior_half_hours":warm,"interior_precip_mm":p,
                "warm_coincident_precip_mm":warm_p,
                "max_temperature_c":max(r["32"] for r in rows),
                "solar_complete":all("36" in r for r in inner)})
            counts[tag]+=1
        t+=timedelta(hours=1)
    # Avoid inflating evidence with overlapping candidate windows.
    selected=[]
    for c in sorted(candidates,key=lambda x:(-x["depth_decline_mm"],x["start_label"])):
        a,b=c["start_label"],c["end_label"]
        if all(b<=s["start_label"] or a>=s["end_label"] for s in selected):
            selected.append(c)
    return {"counts":dict(counts),"overlapping_candidates":candidates,
            "nonoverlapping_candidates":sorted(selected,key=lambda x:x["start_label"])}


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    codes=",".join(sorted(VARIABLES))
    murl=query_url(META,f"codi_variable in ({codes})","codi_variable")
    receipt={"schema":"geo05-xema-warm-screen/1","operational":False,
             "source":"Servei Meteorològic de Catalunya (Meteocat) / Dades Obertes",
             "start_source_label":START.isoformat(),"end_source_label_exclusive":END.isoformat(),
             "metadata_url":murl,"snow_depth_source_unit":"cm","snow_depth_analysis_unit":"mm","stations":{},"actual_melt":None,"actual_rain_on_snow":None,
             "criteria":{"window_h":12,"stride_h":1,"initial_depth_mm_min":50,"decline_mm_min":20,
                         "interior_warm_labels_min":4,"warm_c_min":2,"warm_coincident_precip_mm_min":1},
             "limitations":["Depth decline is not mass loss; settling, wind and sensor effects unresolved",
                "Warm coincident total precipitation does not establish phase",
                "Source timestamps preserved without shifting; interior-label sum only",
                "Regional natural snow stations, not managed pistes; no SWE or direct runoff observation",
                "Overlapping windows not independent; selected candidates descriptive only"]}
    stop=False
    try:
        raw=get(murl)
        (out/"variables.json").write_bytes(raw)
        receipt["metadata_sha256"]=digest(raw)
        metadata(raw)
        receipt["metadata_status"]="PASS"
    except (OSError,ValueError,KeyError,TypeError) as e:
        receipt.update(metadata_status="UNKNOWN",metadata_error=type(e).__name__,metadata_http_status=getattr(e,"code",None))
        stop=True
    for station,name in STATIONS.items():
        result={"name":name,"status":"UNKNOWN"}
        receipt["stations"][station]=result
        if stop:
            result["status"]="NOT_REQUESTED_AFTER_METADATA_FAILURE_OR_RATE_LIMIT"
            continue
        q=",".join("'"+k+"'" for k in sorted(VARIABLES))
        where=(f"codi_estacio='{station}' AND codi_base='SH' AND codi_variable in ({q}) "
               f"AND data_lectura>='{START.isoformat()}' AND data_lectura<'{END.isoformat()}'")
        url=query_url(DATA,where,"data_lectura,codi_variable,id")
        result["url"]=url
        try:
            raw=get(url)
            (out/f"{station}.json").write_bytes(raw)
            result["raw_sha256"]=digest(raw)
            rows=records(raw)
            valid,counts=qc(rows,station)
            result.update(raw_rows=len(rows),qc=counts,**screen(valid))
            result["status"]="SCREENED" if result["counts"].get("windows_complete",0) else "UNKNOWN_NO_COMPLETE_WINDOW"
        except (OSError,ValueError,KeyError,TypeError) as e:
            result.update(error_type=type(e).__name__,http_status=getattr(e,"code",None))
            if getattr(e,"code",None)==429:
                stop=True
    receipt["acquired_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({s:{"status":v["status"],"counts":v.get("counts"),"qc":v.get("qc"),
                        "nonoverlapping_candidates":v.get("nonoverlapping_candidates"),"error":v.get("error_type")}
                     for s,v in receipt["stations"].items()},ensure_ascii=False))
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    run(p.parse_args().out_dir)
