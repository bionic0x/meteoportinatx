#!/usr/bin/env python3
"""Frozen pre-event station/node terrain screening, not a precipitation correction."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import regional_grid_sma_spatial as spatial
import regional_grid_sma_06utc as align
import regional_grid_terrain_solar as terrain

LIMIT=300.
STEP_M=100.

def sha(b):return hashlib.sha256(b).hexdigest()

def barrier(sample,station,node):
    d=spatial.distance(station,node)*1000
    n=max(1,math.ceil(d/STEP_M))
    heights=[sample(station[0]+(node[0]-station[0])*i/n,
                    station[1]+(node[1]-station[1])*i/n) for i in range(n+1)]
    if not all(type(z) in (float,int) and math.isfinite(z) for z in heights):
        return {"state":"UNKNOWN_DEM_COVERAGE","samples":len(heights),"valid_samples":sum(z is not None for z in heights)}
    # Match the existing residual-relief definition (station DEM and model surface).
    b=max(0.,max(heights)-max(heights[0],node[2]))
    # Separate diagnostic using DEM elevations at BOTH endpoints, not model elevation.
    b_dem=max(0.,max(heights)-max(heights[0],heights[-1]))
    return {"state":"BARRIER_REJECTED" if b>=LIMIT else "BARRIER_SCREEN_PASSED",
            "barrier_m":round(b,2),"dem_endpoint_barrier_m":round(b_dem,2),
            "dem_station_m":round(heights[0],2),"dem_node_m":round(heights[-1],2),
            "dem_peak_m":round(max(heights),2),"station_dem_minus_metadata_m":round(heights[0]-station[2],2),
            "samples":len(heights),"sample_spacing_m":round(d/n,2)}

def run(stations,source,aligned,out):
    now=dt.datetime.now(dt.timezone.utc)
    if now>=align.START:raise ValueError("prospective screening deadline passed")
    out.mkdir(parents=True,exist_ok=False)
    spatial.run(stations,source,out/"spatial")
    sr=(out/"spatial/manifest.json").read_bytes();sm=json.loads(sr)
    ar=(aligned/"manifest.json").read_bytes();am=json.loads(ar)
    if am["schema"]!="regional-sma-06utc-freeze/1" or am["source_manifest_sha256"]!=sm["frozen_manifest_sha256"]:
        raise ValueError("spatial and temporal source lineage mismatch")
    if align.stamp(am["frozen_at"])>now:raise ValueError("future alignment")
    ix={}
    for row in am["records"]:
        r=dict(row);h=r.pop("record_sha256")
        if align.identity(r)!=h:raise ValueError("aligned record digest mismatch")
        k=(r["model"],tuple(r["native_location"]),r["valid_to"])
        if k in ix:raise ValueError("duplicate native window")
        ix[k]=h
    dem=terrain.DEM(terrain.ROOT)
    report={"schema":"regional-sma-terrain-audit/1","frozen_at":now.isoformat(),
            "spatial_manifest_sha256":sha(sr),"aligned_manifest_sha256":sha(ar),
            "terrain_manifest_sha256":sha((terrain.ROOT/"manifest.json").read_bytes()),
            "thresholds":{"barrier_m":LIMIT,"sample_step_max_m":STEP_M},
            "stations":{},"admitted_stations":0,"paired_observations":0,"calibrated":False}
    totals=Counter();complete=Counter()
    for label,station in sm["stations"].items():
        loc=station["location"];results={}
        for model,x in station["models"].items():
            if "native_location" not in x:
                results[model]={"geometry":x,"state":"UNKNOWN_NATIVE_NODE"};continue
            n=x["native_location"]
            b=barrier(dem.sample,loc,n)
            windows=[{"valid_from":a,"valid_to":e,"forecast_sha256":ix.get((model,tuple(n),e))} for a,e in am["periods"]]
            valid=x["state"]=="GEOMETRIC_CANDIDATE" and b["state"]=="BARRIER_SCREEN_PASSED"
            count=sum(w["forecast_sha256"] is not None for w in windows)
            state="SPATIOTEMPORAL_CANDIDATE" if valid and count else "REJECTED_OR_UNKNOWN"
            totals[(model,state)]+=1
            if valid:complete[model]+=count
            results[model]={"geometry":x,"barrier":b,"windows":windows,"complete_windows":count,
                            "state":state,"eligible_for_scoring":False}
        report["stations"][label]={"station_id":station["station_id"],"location":loc,"models":results,
            "common_complete_candidate":all(x["state"]=="SPATIOTEMPORAL_CANDIDATE" and x["complete_windows"]==3 for x in results.values()),
            "remaining_gates":["instrument_representativeness","observation_qc","coordinate_datum"]}
    report["counts"]=[{"model":m,"state":s,"stations":n} for (m,s),n in sorted(totals.items())]
    report["complete_candidate_windows"]=dict(complete)
    report["common_complete_candidates"]=sum(s["common_complete_candidate"] for s in report["stations"].values())
    report["terrain_tile_sha256"]=dem.hashes
    report["note"]="GLO-30 derived z10 display tiles, approximate straight-line ridge diagnostic, not airflow trajectory; model surface and DEM endpoint barrier reported separately. Threshold is experimental; no station admitted or skill claimed."
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={**report,"stations":{k:{"models":{m:{"state":r["state"],"barrier":r.get("barrier"),"complete_windows":r.get("complete_windows"),"geometry":r["geometry"]} for m,r in s["models"].items()}} for k,s in report["stations"].items()}}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))
def selftest():
    s=(42.5,1.5,2000);n=(42.5,1.51,2000)
    assert barrier(lambda a,b:2000,s,n)["barrier_m"]==0
    assert barrier(lambda a,b:2400 if 1.503<b<1.507 else 2000,s,n)["state"]=="BARRIER_REJECTED"
    assert barrier(lambda a,b:None if 1.503<b<1.507 else 2000,s,n)["state"]=="UNKNOWN_DEM_COVERAGE"
    assert barrier(lambda a,b:2000,s,(42.5,1.51,1700))["barrier_m"]==0
    print("SMA terrain screening selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("stations","source","aligned","out"):p.add_argument("--"+k,type=Path,default=Path(k))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.stations,a.source,a.aligned,a.out)
