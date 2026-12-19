#!/usr/bin/env python3
"""Masella conditional hourly water demand; explicit hydraulic scenarios only."""
import argparse
import datetime as dt
import json
from pathlib import Path
import math
import regional_grid_masella_native as base
import regional_grid_directional_sx as pilot
import regional_grid_sx_angular as angular
import regional_grid_vertical_bracket as vert
import regional_grid_terrain_solar as terrain
import geo05_microclima as geo
import geo05_simulador as gs
import geo05_ax_hidraulica as ah

UTC=dt.timezone.utc

def demand(tw,speed,gust,direction,profile,p):
    # Explicit joint weather gate and existing E4 curve. Unknown remains unknown.
    _,ok,_,_=angular.flags(tw,speed,gust,direction,profile)
    if ok is None:return None
    if not ok:return 0.
    f=gs.f_produccion(tw,p,p["agua_C"])
    return 3.6*p["q_nom_ls"]*f

def delivery(series,config,p):
    if config is None:return {"state":"UNKNOWN_NO_CURRENT_NETWORK","water_m3":None,"static_pump_kwh":None}
    keys=("capacity_m3","initial_storage_m3","refill_m3h","max_outflow_m3h","head_m","efficiency")
    if any(config.get(k) is None for k in keys):raise ValueError("incomplete scenario")
    c={k:ah.nonnegative(config[k],k) for k in keys}
    ah.lift_kwh(0,c["head_m"],c["efficiency"])
    if c["initial_storage_m3"]>c["capacity_m3"]:raise ValueError("invalid initial storage")
    storage=c["initial_storage_m3"];rows=[]
    for d in series:
        if storage is None or any(v is None for v in d):
            storage=None;rows.append(None);continue
        r=ah.reservoir_step(storage,c["capacity_m3"],c["refill_m3h"],sum(d),c["max_outflow_m3h"])
        if abs(r["start_m3"]+r["inflow_m3"]-r["spill_m3"]-r["delivered_m3"]-r["end_m3"])>1e-8:
            raise ValueError("mass balance")
        storage=r["end_m3"]
        r["static_pump_kwh"]=ah.lift_kwh(r["delivered_m3"],c["head_m"],c["efficiency"])
        r["deposited_mass_kg_assumed"]=r["delivered_m3"]*1000*p["eta"]
        rows.append(r)
    complete=all(r is not None for r in rows)
    return {"state":"HYPOTHETICAL" if complete else "UNKNOWN_INCOMPLETE_TRAJECTORY","config":c,
            "hourly":rows,"water_m3":sum(r["delivered_m3"] for r in rows) if complete else None,
            "static_pump_kwh":sum(r["static_pump_kwh"] for r in rows) if complete else None,
            "deposited_mass_kg_assumed":sum(r["deposited_mass_kg_assumed"] for r in rows) if complete else None,
            "actual_production_m3":None,"actual_energy_kwh":None}

def hourly(row,levels,a,profile,start,p):
    ix={t:i for i,t in enumerate(row["hourly"]["time"])}
    series=[]
    for h in range(1,25):
        t=(start+dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
        if t not in ix:series.append(None);continue
        i=ix[t];v,_=vert.local_bracket(row,i,a["z"],levels)
        if v is None:series.append(None);continue
        series.append(demand(v["tw_c"],*(row["hourly"][k][i] for k in pilot.WIND),profile,p))
    return series

def run(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-masella-native-pilot/1":raise ValueError("wrong source schema")
    osm=pilot.grid.ROOT/"docs/datos/innivacion/osm"
    if pilot.sha((osm/"masella-canones-relieve.csv").read_bytes())!=m["inventory_sha256"]:raise ValueError("inventory digest")
    if pilot.sha((terrain.ROOT/"manifest.json").read_bytes())!=m["terrain_manifest_sha256"]:raise ValueError("terrain digest")
    for f,h in m["terrain_tile_sha256"].items():
        if pilot.sha((terrain.ROOT/f).read_bytes())!=h:raise ValueError("tile digest")
    assets={a["id"]:a for a in geo.leer_activos(osm) if a["estacion"]=="masella" and pilot.grid.finite(a["z"])}
    if len(assets)!=m["inventory_count"]:raise ValueError("inventory count")
    start,end=map(dt.datetime.fromisoformat,m["period"])
    if end-start!=dt.timedelta(hours=24) or any(t.utcoffset()!=dt.timedelta(0) for t in (start,end)):raise ValueError("axis")
    dem=terrain.DEM(terrain.ROOT)
    common=sorted(k for k in assets if all(r["assets"][k]["state"]=="DIAGNOSTIC" and r["assets"][k]["windows"]["mean_only"]["unknown"]==0 for r in m["models"].values()))
    if not common:raise ValueError("no common complete assets")
    report={"schema":"regional-masella-hydraulic-sensitivity/1","source_manifest_sha256":pilot.sha(mr),"period":m["period"],
            "common_assets":common,"models":{},"calibrated":False,"operational":False,
            "note":"Only common admitted OSM candidates, not fleet. Conditional E4 demand with Tw<=-4, mean wind Sx correction, native gust stop. Illustrative capacities normalized to selected sample nominal demand, not actual Masella storage or supply. Static delivery pumping only; no total machine energy or retained depth. No current network data."}
    for model,r in m["models"].items():
        if Path(r["file"]).name!=r["file"]:raise ValueError("unsafe filename")
        raw=(src/r["file"]).read_bytes()
        if pilot.sha(raw)!=r["sha256"]:raise ValueError("weather digest")
        q=json.loads(raw);loc=[q[k] for k in ("latitude","longitude","elevation")]
        if loc!=r["location"]:raise ValueError("native location")
        row,levels=base.normalize(q,model)
        profiles={k:{float(az):v for az,v in m["sx_profiles"][k].items()} for k in common}
        for k in common:
            a=assets[k]
            if base.screen(a,loc,dem)["blockers"]:raise ValueError("geometry gate changed")
            replay=base.diagnose(row,levels,a,start,end,profiles[k])
            if replay["windows"]!=r["assets"][k]["windows"]:raise ValueError("window replay mismatch")
        results={}
        for name,p in gs.SUPUESTOS.items():
            ds=[hourly(row,levels,assets[k],profiles[k],start,p) for k in common]
            series=[list(x) for x in zip(*ds)]
            nominal=len(common)*3.6*p["q_nom_ls"]
            missing=sum(x is None for d in series for x in d)
            lower=sum(x for d in series for x in d if x is not None)
            cases={}
            for fraction in (.25,.5,1.):
                # Synthetic 8h full-nominal reservoir, initially full, no inflow, head 100m.
                config={"capacity_m3":8*nominal,"initial_storage_m3":8*nominal,"refill_m3h":0.,
                        "max_outflow_m3h":fraction*nominal,"head_m":100.,"efficiency":.7}
                cases[str(fraction)]=delivery(series,config,p)
            results[name]={"nominal_sample_m3h":nominal,"demand_lower_m3":lower,
                           "demand_upper_m3":lower+missing*3.6*p["q_nom_ls"],"unknown_samples":missing,
                           "actual_network":delivery(series,None,p),"hypothetical":cases}
        report["models"][model]=results
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({"schema":report["schema"],"common_assets":common,
          "models":{m:{n:{"demand_lower_m3":v["demand_lower_m3"],"demand_upper_m3":v["demand_upper_m3"],
                           "unknown_samples":v["unknown_samples"],"hypothetical":{k:{f:x[f] for f in ("state","water_m3","static_pump_kwh","deposited_mass_kg_assumed")} for k,x in v["hypothetical"].items()}}
                       for n,v in rs.items()} for m,rs in report["models"].items()}},ensure_ascii=False,allow_nan=False))

def selftest():
    p=gs.SUPUESTOS["central"]
    c={"capacity_m3":10.,"initial_storage_m3":10.,"refill_m3h":0.,"max_outflow_m3h":0.,"head_m":100.,"efficiency":.7}
    assert delivery([[5.]],c,p)["water_m3"]==0
    c["max_outflow_m3h"]=8.
    r=delivery([[5.],[9.]],c,p)
    assert r["water_m3"]==10 and r["hourly"][-1]["end_m3"]==0
    assert delivery([[None],[5.]],c,p)["water_m3"] is None
    assert delivery([[5.]],None,p)["water_m3"] is None
    profile={az:0. for az in angular.SECTORS}
    assert demand(-8,0,0,0,profile,p)==18
    assert demand(-8,40,60,0,profile,p)==0
    assert demand(-8,None,0,0,profile,p) is None
    print("Masella hydraulic sensitivity selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("native"))
    p.add_argument("--out",type=Path,default=Path("regional-masella-hydraulic"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.source,a.out)
