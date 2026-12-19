#!/usr/bin/env python3
"""Prospective geometric audit of SMA stations against frozen native model nodes."""
import argparse
from collections import defaultdict, Counter
import hashlib
import json
import math
from pathlib import Path
import regional_grid_sma_stations as sma
import regional_grid_sma_06utc as frozen

DIST_KM=5.
DZ_M=300.

def sha(b):return hashlib.sha256(b).hexdigest()

def distance(a,b):
    la,lo,lb,lob=map(math.radians,(a[0],a[1],b[0],b[1]))
    x=math.sin((la-lb)/2)**2+math.cos(la)*math.cos(lb)*math.sin((lo-lob)/2)**2
    return 6371.0088*2*math.asin(math.sqrt(min(1.,x)))

def choose(loc,locations):
    groups=defaultdict(set)
    for p in locations:
        if p is None:continue
        if len(p)!=3 or not all(type(v) in (int,float) and math.isfinite(v) for v in p):
            raise ValueError("invalid native location")
        groups[tuple(p[:2])].add(p[2])
    if not groups:return {"state":"NO_NODES"}
    d,xy,zs=min((distance(loc,xy),xy,sorted(zs)) for xy,zs in groups.items())
    if len(zs)!=1:return {"state":"CONFLICTING_NATIVE_ELEVATION","distance_km":round(d,3),"coordinates":xy}
    dz=zs[0]-loc[2]
    blockers=[]
    if d>DIST_KM:blockers.append("DISTANCE")
    if abs(dz)>DZ_M:blockers.append("ALTITUDE")
    return {"state":"GEOMETRIC_CANDIDATE" if not blockers else "GEOMETRIC_REJECTED",
            "native_location":[*xy,zs[0]],"distance_km":round(d,3),
            "model_minus_station_m":round(dz,1),"geometric_blockers":blockers,
            "unique_native_coordinates":len(groups),"eligible_for_scoring":False}

def run(stations,source,out):
    sr=(stations/"manifest.json").read_bytes();sm=json.loads(sr)
    if sm["schema"]!="regional-sma-station-sheets/1":raise ValueError("station schema")
    fr=(source/"manifest.json").read_bytes();fm=json.loads(fr)
    if fm["schema"]!="regional-prospective-freeze/1" or fm["file_sha256"]["forecasts.json"]!=frozen.FORECAST_SHA:
        raise ValueError("frozen schema or identity")
    if len(fm["file_sha256"])!=42:raise ValueError("unexpected frozen inventory")
    for p,h in fm["file_sha256"].items():frozen.checked(source,p,h)
    em=json.loads(frozen.checked(source,"ensemble/manifest.json",fm["file_sha256"]["ensemble/manifest.json"]))
    if set(em["models"])!=set(frozen.ens.MODELS):raise ValueError("unexpected models")
    # Nearest node is selected without inspecting snowfall, availability or scores.
    report={"schema":"regional-sma-spatial-audit/1","station_manifest_sha256":sha(sr),
            "frozen_manifest_sha256":sha(fr),"thresholds":{"distance_km":DIST_KM,"absolute_dz_m":DZ_M},
            "selection":"nearest reported native coordinate; no substitution by farther node on rejection",
            "stations":{},"admitted_stations":0,"paired_observations":0,"calibrated":False}
    totals=Counter()
    for label,(sid,expected) in sma.STATIONS.items():
        r=sm["stations"].get(label)
        if not r or r["state"]!="OFFICIAL_SHEET_MATCH_CANDIDATE":continue
        p=r["file"]
        if Path(p).name!=p:raise ValueError("invalid station filename")
        raw=(stations/p).read_bytes()
        if sha(raw)!=r["source_sha256"]:raise ValueError("station digest mismatch")
        parsed=sma.parse(raw,label,sid,expected)
        if parsed["location"]!=r["location"] or parsed["station_id"]!=r["station_id"]:
            raise ValueError("station replay mismatch")
        results={model:choose(r["location"],v["locations"]) for model,v in em["models"].items()}
        for model,x in results.items():
            totals[(model,x["state"])]+=1
        report["stations"][label]={"station_id":sid,"location":r["location"],"models":results,
            "common_geometric_candidate":all(x["state"]=="GEOMETRIC_CANDIDATE" for x in results.values()),
            "remaining_gates":["instrument_and_qc","coordinate_datum","orographic_barrier","06utc_window_coverage"],
            "eligible_for_scoring":False}
    report["counts"]=[{"model":m,"state":s,"stations":n} for (m,s),n in sorted(totals.items())]
    report["common_geometric_candidates"]=sum(r["common_geometric_candidate"] for r in report["stations"].values())
    if not report["stations"]:raise ValueError("no verified station sheets")
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
def selftest():
    loc=(42.5,1.5,2000)
    assert choose(loc,[(42.5,1.5,1900)])["state"]=="GEOMETRIC_CANDIDATE"
    assert choose(loc,[(42.5,1.5,1500),(42.51,1.5,2000)])["state"]=="GEOMETRIC_REJECTED"
    assert choose(loc,[(42.6,1.5,2000)])["geometric_blockers"]==["DISTANCE"]
    assert choose(loc,[(42.5,1.5,1900),(42.5,1.5,2000)])["state"]=="CONFLICTING_NATIVE_ELEVATION"
    assert not choose(loc,[loc])["eligible_for_scoring"]
    print("SMA spatial audit selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--stations",type=Path,default=Path("stations"))
    p.add_argument("--source",type=Path,default=Path("frozen"))
    p.add_argument("--out",type=Path,default=Path("regional-sma-spatial"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.stations,a.source,a.out)
