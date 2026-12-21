#!/usr/bin/env python3
"""Masella native-grid eligibility and deterministic directional sensitivity pilot."""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlencode
import regional_grid_directional_sx as pilot
import regional_grid_sx_angular as angular
import regional_grid_deterministic_phase as det
import regional_grid_vertical_bracket as vert
import regional_grid_terrain_solar as terrain
import regional_grid_sma_terrain as gate
import regional_grid_sma_spatial as spatial
import geo05_microclima as geo
import regional_grid_5d as grid

UTC=dt.timezone.utc
# Fixed global neighbor set; do not extend distance gate.
GLOBAL=((42.25,1.75),(42.25,2.),(42.5,1.75),(42.5,2.))
MODELS=det.MODELS
HOURS=24

def nearest(nodes,a):
    return min(nodes,key=lambda n:(spatial.distance(n,(a["lat"],a["lon"])),tuple(n)))

def screen(a,loc,dem):
    target=[a["lat"],a["lon"],a["z"]]
    d=spatial.distance(target,loc);dz=a["z"]-loc[2]
    b=gate.barrier(dem.sample,target,loc)
    reasons=[]
    if d>pilot.LIMIT_KM:reasons.append("DISTANCE")
    if not 2<=dz<=pilot.LIMIT_DZ:reasons.append("ALTITUDE")
    if b["state"]!="BARRIER_SCREEN_PASSED":reasons.append(b["state"])
    return {"distance_km":d,"target_minus_model_m":dz,"barrier":b,"blockers":reasons}

def normalize(p,model):
    row,levels,audit=det.normalize(p,model)
    ts=row["hourly"]["time"]
    for k,u in pilot.WIND.items():
        name=k+"_"+model if k+"_"+model in p["hourly"] else k
        vals=p["hourly"].get(name)
        if not isinstance(vals,list) or len(vals)!=len(ts) or p["hourly_units"].get(name)!=u:
            raise ValueError("invalid wind field "+k)
        row["hourly"][k]=vals;row["hourly_units"][k]=u
    return row,levels

def diagnose(row,levels,a,start,end,profile):
    ts=row["hourly"]["time"];ix={t:i for i,t in enumerate(ts)}
    dates=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,HOURS+1)]
    if end-start!=dt.timedelta(hours=HOURS) or any(t not in ix for t in dates):raise ValueError("24h axis")
    rows={k:[] for k in ("native","mean_only","both")};reasons=Counter()
    for t in dates:
        i=ix[t];v,why=vert.local_bracket(row,i,a["z"],levels)
        if v is None:vals=(None,None,None)
        else:*vals,why=angular.flags(v["tw_c"],*(row["hourly"][k][i] for k in pilot.WIND),profile)
        if why:reasons[why]+=1
        for k,x in zip(rows,vals):rows[k].append(x)
    return {"windows":{k:{"lower":sum(x is True for x in v),"upper":sum(x is not False for x in v),
                           "unknown":sum(x is None for x in v)} for k,v in rows.items()},"reasons":dict(reasons)}

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    osm=grid.ROOT/"docs/datos/innivacion/osm"
    assets=[a for a in geo.leer_activos(osm) if a["estacion"]=="masella" and grid.finite(a["z"])]
    if not assets or len({a["id"] for a in assets})!=len(assets):raise ValueError("asset inventory")
    # Fixed representative request coordinate: centroid of all inventory points, no weather-dependent selection.
    center=tuple(sum(a[k] for a in assets)/len(assets) for k in ("lat","lon"))
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=HOURS)
    dem=terrain.DEM(terrain.ROOT)
    report={"schema":"regional-masella-native-pilot/1","period":[start.isoformat(),end.isoformat()],
            "inventory_sha256":pilot.sha((osm/"masella-canones-relieve.csv").read_bytes()),
            "inventory_count":len(assets),"request_centroid":center,
            "global_distance_screen":{},"models":{},"cycle_utc":None,"calibrated":False,"operational":False,
            "note":"Global 0.25 degree candidate coordinate screen only; deterministic models use actual returned node coordinates, same 10km/600m/300m gates. One node per family, no alternate node substitution. Hourly deterministic sensitivity, not ensemble probability or production forecast. 16-sector display DEM Sx uncalibrated."}
    for a in assets:
        loc=nearest(GLOBAL,a);d=spatial.distance(loc,(a["lat"],a["lon"]))
        report["global_distance_screen"][a["id"]]={"node":loc,"distance_km":d,"passes":d<=pilot.LIMIT_KM}
    profiles={a["id"]:{az:angular.sx(dem,a["lat"],a["lon"],az) for az in angular.SECTORS} for a in assets}
    for model in MODELS:
        r={"state":"UNKNOWN","requested_at":dt.datetime.now(UTC).isoformat()}
        report["models"][model]=r
        q=urlencode({"latitude":center[0],"longitude":center[1],"elevation":"nan","cell_selection":"nearest","models":model,
                     "hourly":",".join({**det.FIELDS,**pilot.WIND}),"timezone":"GMT","forecast_days":3,"wind_speed_unit":"kmh"})
        url="https://api.open-meteo.com/v1/forecast?"+q;r["url"]=url
        try:
            raw=grid.read_with_retry(url,r)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/(model+".json");f.write_bytes(raw);r.update(file=f.name,sha256=pilot.sha(raw))
            p=json.loads(raw);loc=[p.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc):raise ValueError("invalid native location")
            r["location"]=loc
            r["assets"]={a["id"]:screen(a,loc,dem) for a in assets}
            row,levels=normalize(p,model);r["active_levels"]=levels
            for a in assets:
                v=r["assets"][a["id"]]
                if v["blockers"]:v["state"]="GEOMETRIC_REJECTED";continue
                v.update(diagnose(row,levels,a,start,end,profiles[a["id"]]),state="DIAGNOSTIC")
            r["state"]="DIAGNOSTIC" if any(v["state"]=="DIAGNOSTIC" for v in r["assets"].values()) else "NO_ELIGIBLE_ASSETS"
        except Exception as exc:r["error"]=str(exc)
        r["retrieved_at"]=dt.datetime.now(UTC).isoformat()
    report["terrain_manifest_sha256"]=pilot.sha((terrain.ROOT/"manifest.json").read_bytes())
    report["terrain_tile_sha256"]=dem.hashes
    report["sx_profiles"]=profiles
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({"schema":report["schema"],"inventory_count":len(assets),"centroid":center,
          "global_pass":sum(v["passes"] for v in report["global_distance_screen"].values()),
          "global_min_distance_km":min(v["distance_km"] for v in report["global_distance_screen"].values()),
          "models":{m:{"state":r["state"],"location":r.get("location"),"error":r.get("error"),
                       "active_levels":r.get("active_levels"),"counts":dict(Counter(v.get("state","UNKNOWN") for v in r.get("assets",{}).values())),
                       "blockers":dict(Counter(b for v in r.get("assets",{}).values() for b in v["blockers"])),
                       "resolved_windows":{k:v["windows"] for k,v in r.get("assets",{}).items() if "windows" in v}}
                    for m,r in report["models"].items()}},ensure_ascii=False,allow_nan=False))
    return any(r.get("file") for r in report["models"].values())

def selftest():
    a={"lat":42.34,"lon":1.9,"z":1800.}
    assert spatial.distance(nearest(GLOBAL,a),(a["lat"],a["lon"]))>10
    s=screen(a,[42.34,1.9,1700],type("Flat",(),{"sample":lambda self,lat,lon:1800.})())
    assert not s["blockers"]
    angular.selftest()
    print("Masella native pilot selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-masella-native"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if run(a.out) else 2)
