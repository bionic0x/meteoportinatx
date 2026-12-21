#!/usr/bin/env python3
"""Directional Sx sensitivity on OSM candidate assets, not a local wind or production forecast."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
import regional_grid_snowmaking_wind as wind
import regional_grid_snowmaking_thermal as thermal
import regional_grid_vertical_bracket as vert
import regional_grid_sma_terrain as terrain_gate
import regional_grid_sma_spatial as spatial
import regional_grid_terrain_solar as terrain
import geo05_microclima as geo
import regional_grid_phase as phase
import regional_grid_gefs_vertical as gefs
import regional_grid_slr as slr
import regional_grid_5d as grid

UTC=dt.timezone.utc
NODE=(42.5,1.75)
LIMIT_KM=10.
LIMIT_DZ=600.
MAX_ASSETS=12
WIND={**wind.WIND,"wind_direction_10m":"°"}
THRESHOLD=-4.
SPEED=8.
GUST=15.

def sha(b):return hashlib.sha256(b).hexdigest()

def select(assets):
    rows=[a for a in assets if a["estacion"]=="grandvalira" and grid.finite(a["z"])
          and spatial.distance(NODE,(a["lat"],a["lon"]))<=LIMIT_KM]
    if len({a["id"] for a in rows})!=len(rows):raise ValueError("duplicate OSM candidate")
    return sorted(rows,key=lambda a:(spatial.distance(NODE,(a["lat"],a["lon"])),a["id"]))[:MAX_ASSETS]

def flags(tw,speed,gust,direction,sx):
    if not all(grid.finite(v) for v in (tw,speed,gust,direction)) or not 0<=direction<=360 or not 0<=speed<=300 or not 0<=gust<=300:
        return None,None,None,"INVALID_FORCING"
    raw=tw<=THRESHOLD and speed/3.6<=SPEED and gust/3.6<=GUST
    k,reason=geo.factor_viento(sx,direction)
    if reason:
        return raw,None,None,"UNKNOWN_SX_SECTOR"
    mean_only=tw<=THRESHOLD and speed*k/3.6<=SPEED and gust/3.6<=GUST
    both=tw<=THRESHOLD and speed*k/3.6<=SPEED and gust*k/3.6<=GUST
    return raw,mean_only,both,None

def bounds(rows):
    if not rows:return None
    lo=[sum(v is True for v in row) for row in rows]
    hi=[sum(v is not False for v in row) for row in rows]
    return {"lower_hours":vert.stats(lo),"upper_hours":vert.stats(hi),
            "complete_members":sum(all(v is not None for v in row) for row in rows),
            "missing_samples":sum(v is None for row in rows for v in row)}

def analyze(row,model,start,end,assets,dem,flag_fn=flags):
    ts,data,units,levels,n=thermal.parse(row,model)
    if model==phase.MODEL:
        ts2,wd=slr.parse(row,{"snowfall":"cm",**WIND})
        if ts2!=ts:raise ValueError("wind time mismatch")
    else:
        wd={}
        for k,u in WIND.items():
            state,values=gefs.field_audit(row,k,u,ts,set(data["snowfall"]))
            if state!="PRESENT":raise ValueError(f"{k}: {state}")
            wd[k]=values
    if any(set(wd[k])!=set(data["snowfall"]) for k in WIND):raise ValueError("wind roster mismatch")
    dates=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,73)]
    ix={t:i for i,t in enumerate(ts)}
    if end-start!=dt.timedelta(hours=72) or any(t not in ix for t in dates):raise ValueError("72h axis")
    loc=[row[k] for k in ("latitude","longitude","elevation")]
    results={}
    for a in assets:
        target=[a["lat"],a["lon"],a["z"]]
        d=spatial.distance(target,loc);dz=a["z"]-loc[2]
        b=terrain_gate.barrier(dem.sample,target,loc)
        blockers=[]
        if d>LIMIT_KM:blockers.append("DISTANCE")
        if not 2<=dz<=LIMIT_DZ:blockers.append("ALTITUDE")
        if b["state"]!="BARRIER_SCREEN_PASSED":blockers.append(b["state"])
        meta={"location":target,"piste_link":a["pista_estado"],"machine_model":a["modelo_maquina"],
              "distance_km":d,"target_minus_model_m":dz,"barrier":b,"sx":a["sx"],"blockers":blockers}
        if blockers:
            results[a["id"]]={**meta,"state":"GEOMETRIC_REJECTED"};continue
        samples={k:[] for k in ("native","mean_only","both")};reasons=Counter()
        for mid in sorted(data["snowfall"],key=str):
            r={"elevation":loc[2],"hourly":{"time":ts,**{k:v[mid] for k,v in data.items()}},"hourly_units":units}
            flags_by_case=[[],[],[]]
            for t in dates:
                i=ix[t];v,why=vert.local_bracket(r,i,a["z"],levels)
                if v is None:
                    vals=(None,None,None);reasons[why]+=1
                else:
                    *vals,why=flag_fn(v["tw_c"],*(wd[k][mid][i] for k in WIND),a["sx"])
                    if why:reasons[why]+=1
                for j,x in enumerate(vals):flags_by_case[j].append(x)
            for k,values in zip(samples,flags_by_case):samples[k].append(values)
        results[a["id"]]={**meta,"state":"DIRECTIONAL_SENSITIVITY","members":n,"reasons":dict(reasons),
                         "windows":{k:bounds(v) for k,v in samples.items()},"operational":False}
    return results

def main(out):
    out.mkdir(parents=True,exist_ok=False)
    osm=grid.ROOT/"docs/datos/innivacion/osm"
    asset_file=osm/"grandvalira-canones-relieve.csv"
    assets=select(geo.leer_activos(osm))
    if not assets:raise ValueError("no selected assets")
    dem=terrain.DEM(terrain.ROOT)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"schema":"regional-directional-sx/1","period":[start.isoformat(),end.isoformat()],
            "asset_sha256":sha(asset_file.read_bytes()),"selected_ids":[a["id"] for a in assets],
            "selection":"nearest 12 eligible inventory coordinates to fixed request node before weather capture; no replacements",
            "models":{},"cycle_utc":None,"calibrated":False,"operational":False,
            "note":"OSM candidate assets are not confirmed installations or operating equipment. GEO-05 Sx factor is uncalibrated; native 10m wind direction does not represent actual gun-level direction. Four sectors only; unresolved samples remain bounded, not filled. Mean-only and mean+gust scenarios separate; latter explicitly hypothetical."}
    for model,fields in ((phase.MODEL,phase.FIELDS),(gefs.MODEL,gefs.FIELDS)):
        rec={"state":"UNKNOWN","requested_at":dt.datetime.now(UTC).isoformat()}
        report["models"][model]=rec
        q=urlencode({"latitude":NODE[0],"longitude":NODE[1],"elevation":"nan","cell_selection":"nearest",
                     "models":model,"hourly":",".join({**fields,**WIND}),"timezone":"GMT","forecast_days":5,"wind_speed_unit":"kmh"})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q;rec["url"]=url
        try:
            raw=grid.read_with_retry(url,rec)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/(model+".json");f.write_bytes(raw)
            rec.update(file=f.name,sha256=sha(raw))
            row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or any(abs(a-b)>1e-4 for a,b in zip(NODE,loc)):raise ValueError("native node mismatch")
            rec["location"]=loc
            rec["assets"]=analyze(row,model,start,end,assets,dem)
            rec["state"]="DIAGNOSTIC" if any(a["state"]=="DIRECTIONAL_SENSITIVITY" for a in rec["assets"].values()) else "NO_ELIGIBLE_ASSETS"
        except Exception as exc:rec["error"]=str(exc)
        rec["retrieved_at"]=dt.datetime.now(UTC).isoformat()
    report["terrain_manifest_sha256"]=sha((terrain.ROOT/"manifest.json").read_bytes())
    report["terrain_tile_sha256"]=dem.hashes
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    for model,r in report["models"].items():
        print(json.dumps({"model":model,**{k:v for k,v in r.items() if k not in ("attempts","url")}},ensure_ascii=False,allow_nan=False))
    return any(r.get("file") for r in report["models"].values())

def selftest():
    sx={"N":20.,"NW":0.,"W":0.,"S":0.}
    assert flags(-5,36,60,0,sx)==(False,False,True,None)
    assert flags(-5,10,20,90,sx)==(True,None,None,"UNKNOWN_SX_SECTOR")
    assert bounds([[True,None,False]])["upper_hours"]["p50"]==2
    assert bounds([[True,None,False]])["lower_hours"]["p50"]==1
    print("Directional Sx sensitivity selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-directional-sx"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
