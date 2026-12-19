#!/usr/bin/env python3
"""November extension of the preregistered XEMA warm-depth decline screen."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from collections import Counter

from geo05_warm_episode_screen import (
    META, DATA, STATIONS, VARIABLES, digest, get, query_url, records, metadata, qc, screen,
)

START=datetime(2026,11,1)
END=datetime(2026,12,1)


def windows():
    return [(START+timedelta(days=i),START+timedelta(days=i+10)) for i in (0,10,20)]


def combine(chunks,station):
    """No invented boundary values, no loss of windows crossing capture boundaries."""
    combined={}
    counts=Counter()
    for start,end,raw in chunks:
        values,c=qc(records(raw),station,start,end)
        if set(combined)&set(values):
            raise ValueError("Duplicate capture labels")
        combined.update(values)
        counts.update(c)
    return dict(counts),screen(combined,START,END)


def run(out,fetch=get):
    out.mkdir(parents=True,exist_ok=True)
    codes=",".join(sorted(VARIABLES))
    murl=query_url(META,f"codi_variable in ({codes})","codi_variable")
    receipt={"schema":"geo05-xema-november-screen/1","operational":False,
             "start_source_label":START.isoformat(),"end_source_label_exclusive":END.isoformat(),
             "source":"Meteocat / Dades Obertes","metadata_url":murl,"stations":{},
             "snow_depth_source_unit":"cm","snow_depth_analysis_unit":"mm",
             "criteria":{"window_h":12,"stride_h":1,"initial_depth_mm_min":50,"decline_mm_min":20,
                         "interior_warm_labels_min":4,"warm_c_min":2,"warm_coincident_precip_mm_min":1},
             "actual_melt":None,"actual_rain_on_snow":None}
    stop=False
    try:
        raw=fetch(murl)
        (out/"variables.json").write_bytes(raw)
        receipt["metadata_sha256"]=digest(raw)
        metadata(raw)
        receipt["metadata_status"]="PASS"
    except (OSError,ValueError,TypeError,KeyError) as e:
        receipt.update(metadata_status="UNKNOWN",metadata_error=type(e).__name__,http_status=getattr(e,"code",None))
        stop=True
    for station,name in STATIONS.items():
        result={"name":name,"chunks":[]}
        receipt["stations"][station]=result
        accepted=[]
        for start,end in windows():
            item={"start":start.isoformat(),"end_exclusive":end.isoformat()}
            result["chunks"].append(item)
            if stop:
                item["status"]="NOT_REQUESTED_AFTER_METADATA_FAILURE_OR_RATE_LIMIT"
                continue
            q=",".join("'"+k+"'" for k in sorted(VARIABLES))
            where=(f"codi_estacio='{station}' AND codi_base='SH' AND codi_variable in ({q}) "
                   f"AND data_lectura>='{start.isoformat()}' AND data_lectura<'{end.isoformat()}'")
            url=query_url(DATA,where,"data_lectura,codi_variable,id")
            item["url"]=url
            try:
                raw=fetch(url)
                file=f"{station}-{start:%Y%m%d}.json"
                (out/file).write_bytes(raw)
                item.update(file=file,sha256=digest(raw))
                rows=records(raw)
                qc(rows,station,start,end)
                accepted.append((start,end,raw))
                item.update(status="CAPTURED",raw_rows=len(rows))
            except (OSError,ValueError,TypeError,KeyError) as e:
                item.update(status="UNKNOWN",error=type(e).__name__,http_status=getattr(e,"code",None))
                stop=getattr(e,"code",None)==429
        counts,selection=combine(accepted,station)
        result.update(qc=counts,**selection)
        result["status"]="SCREENED" if selection["counts"].get("windows_complete",0) else "UNKNOWN_NO_COMPLETE_WINDOW"
    receipt["acquired_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({s:{"status":v["status"],"counts":v["counts"],"qc":v["qc"],
                         "chunks":[{k:c.get(k) for k in ("status","raw_rows","error","http_status")} for c in v["chunks"]],
                         "nonoverlapping_candidates":v["nonoverlapping_candidates"]} for s,v in receipt["stations"].items()}))
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    run(p.parse_args().out_dir)
