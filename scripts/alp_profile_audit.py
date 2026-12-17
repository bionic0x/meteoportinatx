#!/usr/bin/env python3
"""Explain missing vertical profile coverage without substituting meteorology."""
import argparse
import json
from collections import Counter
from pathlib import Path

from alp_microclimate import read_records, column, finite, LEVELS, STATIONS, interpolate


def audit(rec):
    rows=rec["original"]["json"]
    rows=rows if isinstance(rows,list) else [rows]
    out={}
    for row,p in zip(rows,rec["puntos"]):
        if p["id"] not in STATIONS.values():
            continue
        h=row["hourly"]
        model=rec["modelo"]
        counts=Counter()
        lowest=[]
        highest=[]
        fields={}
        n=len(h["time"])
        for key in ["temperature_2m","dew_point_2m","relative_humidity_2m","surface_pressure"]+[f"{v}_{l}hPa" for l in LEVELS for v in ("geopotential_height","temperature","relative_humidity")]:
            name=key+"_"+model if key+"_"+model in h else key
            v=h.get(name)
            fields[key]={"unit":row.get("hourly_units",{}).get(name),
                         "known":sum(finite(x) for x in v) if isinstance(v,list) else 0}
        for i in range(n):
            pts=column(row,model,i)
            counts[str(len(pts))]+=1
            if pts:
                lowest.append(pts[0][0])
                highest.append(pts[-1][0])
            for z in (1600,1700,1800,2000,2200,2400,2500,2550):
                if interpolate(pts,z) is not None:
                    counts[f"usable_{z}"]+=1
        out[p["id"]]={"model_surface_m":row.get("elevation"),"hours":n,"fields":fields,
                      "level_counts":dict(counts),"lowest_valid_m_range":[min(lowest),max(lowest)] if lowest else None,
                      "highest_valid_m_range":[min(highest),max(highest)] if highest else None}
    return {"model":rec["modelo"],"cycle":rec["tiempos"],"stations":out}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=[{**audit(r),"record_sha256":h} for r,h in read_records(a.archive)]
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps([{"model":r["model"],"stations":{k:{kk:vv for kk,vv in v.items() if kk!="fields"} for k,v in r["stations"].items()}} for r in result]))


if __name__=="__main__":
    main()
