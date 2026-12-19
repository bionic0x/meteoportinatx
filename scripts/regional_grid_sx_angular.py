#!/usr/bin/env python3
"""Paired angular-resolution sensitivity on identical archived forecasts and DEM tiles."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path
import regional_grid_directional_sx as pilot
import regional_grid_terrain_solar as terrain
import geo05_microclima as geo

SECTORS=tuple(i*22.5 for i in range(16))
FOUR=(0.,315.,270.,180.)
DISTANCES=tuple(range(125,1001,125))
FAN=tuple(range(-15,16,5))

def sx(dem,lat,lon,az):
    z=dem.sample(lat,lon)
    if not pilot.grid.finite(z):return None
    rays=[]
    for a in FAN:
        angles=[]
        for d in DISTANCES:
            h=dem.sample(*terrain.destination(lat,lon,(az+a)%360,d))
            if not pilot.grid.finite(h):return None
            angles.append(math.degrees(math.atan2(h-z,d)))
        rays.append(max(angles))
    return sum(rays)/len(rays)

def angular_sx(values,direction):
    if not pilot.grid.finite(direction) or not 0<=direction<=360:return None
    az=sorted(float(k) for k in values)
    if az!=list(SECTORS):raise ValueError("invalid sector roster")
    p=(direction%360)/22.5;i=int(p);w=p-i
    a=values[az[i]];b=values[az[(i+1)%16]]
    if not pilot.grid.finite(a):return None
    if w==0:return a
    if not pilot.grid.finite(b):return None
    return (1-w)*a+w*b

def flags(tw,speed,gust,direction,values):
    if not all(pilot.grid.finite(v) for v in (tw,speed,gust,direction)) or not 0<=direction<=360 or not 0<=speed<=300 or not 0<=gust<=300:
        return None,None,None,"INVALID_FORCING"
    raw=tw<=pilot.THRESHOLD and speed/3.6<=pilot.SPEED and gust/3.6<=pilot.GUST
    x=angular_sx(values,direction)
    if x is None:return raw,None,None,"UNKNOWN_SX_SECTOR"
    k=max(.5,min(1.5,1-.03*x))
    return raw,tw<=pilot.THRESHOLD and speed*k/3.6<=pilot.SPEED and gust/3.6<=pilot.GUST,tw<=pilot.THRESHOLD and speed*k/3.6<=pilot.SPEED and gust*k/3.6<=pilot.GUST,None

def run(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-directional-sx/1":raise ValueError("source schema")
    osm=pilot.grid.ROOT/"docs/datos/innivacion/osm"
    if pilot.sha((osm/"grandvalira-canones-relieve.csv").read_bytes())!=m["asset_sha256"]:raise ValueError("inventory digest mismatch")
    if pilot.sha((terrain.ROOT/"manifest.json").read_bytes())!=m["terrain_manifest_sha256"]:raise ValueError("terrain manifest mismatch")
    for f,h in m["terrain_tile_sha256"].items():
        if pilot.sha((terrain.ROOT/f).read_bytes())!=h:raise ValueError("original tile mismatch")
    assets=pilot.select(geo.leer_activos(osm))
    if [a["id"] for a in assets]!=m["selected_ids"]:raise ValueError("asset selection changed")
    dem=terrain.DEM(terrain.ROOT)
    start,end=map(dt.datetime.fromisoformat,m["period"])
    profiles={a["id"]:{az:sx(dem,a["lat"],a["lon"],az) for az in SECTORS} for a in assets}
    four=[{**a,"sx":{s:profiles[a["id"]][float(az)] for s,az in geo.SECTORES.items()}} for a in assets]
    sixteen=[{**a,"sx":profiles[a["id"]]} for a in assets]
    report={"schema":"regional-sx-angular-replay/1","source_manifest_sha256":pilot.sha(mr),"period":m["period"],
            "sectors_deg":SECTORS,"radius_m":1000,"ray_step_m":125,"fan_offsets_deg":FAN,
            "terrain_source":"GLO-30 display tiles z10; not original 30m DEM",
            "models":{},"profiles":profiles,"calibrated":False,"operational":False,
            "note":"Original inventory Sx uses a different DEM scale/radius. Compare four vs sixteen on identical display DEM and 1km radius to isolate angular sampling; original comparison also includes terrain-scale differences. No actual wind validation. Linear circular interpolation, no filling missing rays."}
    for model,r in m["models"].items():
        if r["state"]!="DIAGNOSTIC":continue
        if Path(r["file"]).name!=r["file"]:raise ValueError("unsafe filename")
        raw=(src/r["file"]).read_bytes()
        if pilot.sha(raw)!=r["sha256"]:raise ValueError("weather digest mismatch")
        row=json.loads(raw)
        if [row[k] for k in ("latitude","longitude","elevation")]!=r["location"]:raise ValueError("location mismatch")
        original=pilot.analyze(row,model,start,end,assets,dem)
        if original!=r["assets"]:raise ValueError("original replay mismatch")
        a=pilot.analyze(row,model,start,end,four,dem)
        b=pilot.analyze(row,model,start,end,sixteen,dem,flag_fn=flags)
        for k in original:
            if original[k]["state"]!=a[k]["state"] or a[k]["state"]!=b[k]["state"]:raise ValueError("geometry gate changed")
            if a[k]["state"]=="DIRECTIONAL_SENSITIVITY" and not original[k]["windows"]["native"]==a[k]["windows"]["native"]==b[k]["windows"]["native"]:
                raise ValueError("native baseline changed")
        report["models"][model]={"original":original,"four_same_dem":a,"sixteen_same_dem":b}
    if not report["models"]:raise ValueError("no diagnostic models")
    report["terrain_tile_sha256"]=dem.hashes
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    for model,r in report["models"].items():
        compact={}
        for k,a in r["original"].items():
            if a["state"]!="DIRECTIONAL_SENSITIVITY":continue
            compact[k]={"z":a["location"][2],**{label:{mode:[v["lower_hours"]["p50"],v["upper_hours"]["p50"],v["missing_samples"]] for mode,v in r[label][k]["windows"].items()} for label in r}}
        print(json.dumps({"model":model,"assets":compact},ensure_ascii=False,allow_nan=False))

def selftest():
    v={a:0. for a in SECTORS};v[337.5]=10.
    assert angular_sx(v,348.75)==5 and angular_sx(v,360)==0
    v[337.5]=None
    assert angular_sx(v,348.75) is None
    assert angular_sx(v,0)==0
    assert flags(-5,10,20,90,v)==(True,True,True,None)
    print("Sx angular replay selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("directional"))
    p.add_argument("--out",type=Path,default=Path("regional-sx-angular"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.source,a.out)
