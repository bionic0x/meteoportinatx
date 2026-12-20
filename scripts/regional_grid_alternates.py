#!/usr/bin/env python3
"""Replay existing SLR archive at alternate native nodes; no network or new cycle."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import math
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_residual as residual

def read_archive(src):
    m=json.loads((src/"manifest.json").read_text())
    nodes={}
    checked=0
    for sid,s in m["stations"].items():
        for rec in s["requests"]:
            if "file" not in rec: continue
            if Path(rec["file"]).name!=rec["file"]: raise ValueError("invalid path")
            raw=(src/rec["file"]).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=rec["sha256"]: raise ValueError("hash mismatch")
            checked+=1
            if rec["status"]!="OK" or not rec["direct_swe_requested"]: continue
            r=json.loads(raw)
            loc=tuple(r[k] for k in ("latitude","longitude","elevation"))
            ts,data=slr.parse(r,{**slr.FIELDS,slr.SWE:"mm"})
            signature=hashlib.sha256(json.dumps(r["hourly"],sort_keys=True,separators=(",",":")).encode()).hexdigest()
            nodes.setdefault(loc,[]).append((sid,signature,ts,data))
    return m,nodes,checked

def distance(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,(*a,*b))
    x=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(x)))

def replay(src,out):
    m,nodes,n=read_archive(src)
    path=grid.ROOT/"src/pirineo_orografia.json"
    if hashlib.sha256(path.read_bytes()).hexdigest()!=m["relief_sha256"]: raise ValueError("relief version mismatch")
    doc=json.loads(path.read_text())
    start,end=map(dt.datetime.fromisoformat,(m["start"],m["end"]))
    report={"experimental":True,"source_manifest_sha256":hashlib.sha256((src/"manifest.json").read_bytes()).hexdigest(),
            "checked_files":n,"period":[m["start"],m["end"]],"nodes":len(nodes),"stations":{},
            "note":"Alternate nodes are a separate spatial sensitivity; no selection by snowfall, no cycle attestation, no promotion to operational forecast."}
    for sid in slr.STATIONS:
        s=doc["puntos"][sid]
        rows=[]
        for loc,versions in nodes.items():
            la,lo,z=loc
            check=residual.node_check({"latitude":la,"longitude":lo,"elevation":z},s,doc)
            if not check["eligible"]: continue
            d=distance((s["lat"],s["lon"]),(la,lo))
            row={"location":loc,"distance_km":round(d,2),"barrier":check["barrier"],
                 "source_stations":[v[0] for v in versions],"state":"UNKNOWN"}
            if len({v[1] for v in versions})!=1:
                row["reason"]="conflicting archived payloads at same coordinate"
            elif d>25:
                row["reason"]="distance exceeds experimental 25 km cutoff"
            else:
                _,_,ts,data=versions[0]
                row.update(slr.paired(ts,data,start,end,z,s,doc,True))
            rows.append(row)
        rows.sort(key=lambda r:r["distance_km"])
        report["stations"][sid]=rows
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    compact={k:[{a:b for a,b in r.items() if a!="members"} for r in v] for k,v in report["stations"].items()}
    print(json.dumps({"nodes":report["nodes"],"checked_files":n,"stations":compact},allow_nan=False))

def selftest():
    assert distance((42,2),(42,2))==0
    assert 110<distance((42,2),(43,2))<112
    print("alternate node selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("slr"))
    p.add_argument("--out",type=Path,default=Path("regional-alternates"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: replay(a.source,a.out)
