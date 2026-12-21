#!/usr/bin/env python3
"""Replay conditional artificial-snow mass on H9 patches, no actual piste forecast."""
import argparse
import datetime as dt
import json
from pathlib import Path
import math
import regional_grid_masella_hydraulic as hyd
import regional_grid_masella_native as base
import regional_grid_directional_sx as pilot
import regional_grid_vertical_bracket as vert
import regional_grid_terrain_solar as terrain
import geo05_microclima as geo
import geo05_simulador as gs
import alp_snowpack as pack

def close(a,b):
    if not math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-8):raise ValueError("mass/lineage mismatch")

def allocate(demands,delivered):
    if not all(pack.finite(v) and v>=0 for v in [*demands,delivered]):raise ValueError("invalid delivery")
    total=sum(demands)
    if delivered>total+1e-8:raise ValueError("delivery exceeds demand")
    q=[delivered*v/total for v in demands] if total else [0.]*len(demands)
    close(sum(q),delivered)
    return q

def simulate(row,levels,assets,start,demands,delivery,p):
    if delivery["state"]!="HYPOTHETICAL":raise ValueError("incomplete hydraulic trajectory")
    area=p["area_influencia_m2"]
    if p["rho_prod"]!=pack.P["rho_prod"]:raise ValueError("H9 artificial density mismatch")
    if len(demands)!=24 or len(delivery["hourly"])!=24:raise ValueError("production interval")
    states=[(0.,0.,0.) for _ in assets]
    deposited=[0.]*len(assets);runoff=[0.]*len(assets);melt=[0.]*len(assets)
    ix={t:i for i,t in enumerate(row["hourly"]["time"])}
    result={};last=None;max_res=0.;alive=True
    for h in range(1,73):
        stamp=(start+dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
        i=ix.get(stamp)
        v=[vert.local_bracket(row,i,a["z"],levels)[0] for a in assets] if i is not None else []
        if not alive or len(v)!=len(assets) or any(x is None for x in v):
            alive=False
            if h in (24,48,72):result[str(h)]={"state":"UNKNOWN_MISSING_FORCING"}
            continue
        if h<=24:
            r=delivery["hourly"][h-1]
            q=allocate(demands[h-1],r["delivered_m3"])
            mass=[x*1000*p["eta"] for x in q]
            close(sum(mass),r["deposited_mass_kg_assumed"])
        else:mass=[0.]*len(assets)
        for j,x in enumerate(v):
            art=mass[j]/area
            states[j],f=pack.advance(states[j],x["t_c"],x["tw_c"],0.,0.,art,natural_swe_mm=0.)
            deposited[j]+=mass[j];runoff[j]+=f["runoff_mm"]*area;melt[j]+=f["melt_mm"]*area
            max_res=max(max_res,abs(f["mass_residual_mm"]))
            close(deposited[j],(states[j][0]+states[j][1])*area+runoff[j])
        snap={"state":"CONDITIONAL_ARTIFICIAL_ONLY","hour":h,"deposited_kg":sum(deposited),
              "solid_kg":sum(s[0]*area for s in states),"liquid_kg":sum(s[1]*area for s in states),
              "runoff_kg":sum(runoff),"gross_melt_kg":sum(melt),
              "solid_depth_cm_by_asset":{a["id"]:s[2]*100 for a,s in zip(assets,states)}}
        close(snap["deposited_kg"],snap["solid_kg"]+snap["liquid_kg"]+snap["runoff_kg"])
        last=snap
        if h in (24,48,72):result[str(h)]=snap
    if "24" in result and result["24"]["state"]=="CONDITIONAL_ARTIFICIAL_ONLY":
        close(result["24"]["deposited_kg"],delivery["deposited_mass_kg_assumed"])
    return {"checkpoints":result,"last_complete":last,"max_step_mass_residual_mm":max_res}

def run(src,hydsrc,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    hr=(hydsrc/"manifest.json").read_bytes();hm=json.loads(hr)
    if m["schema"]!="regional-masella-native-pilot/1" or hm["schema"]!="regional-masella-hydraulic-sensitivity/1" or hm["source_manifest_sha256"]!=pilot.sha(mr) or hm["period"]!=m["period"]:raise ValueError("source lineage")
    osm=pilot.grid.ROOT/"docs/datos/innivacion/osm"
    if pilot.sha((osm/"masella-canones-relieve.csv").read_bytes())!=m["inventory_sha256"]:raise ValueError("inventory digest")
    if pilot.sha((terrain.ROOT/"manifest.json").read_bytes())!=m["terrain_manifest_sha256"]:raise ValueError("terrain digest")
    for f,h in m["terrain_tile_sha256"].items():
        if pilot.sha((terrain.ROOT/f).read_bytes())!=h:raise ValueError("tile digest")
    byid={a["id"]:a for a in geo.leer_activos(osm) if a["estacion"]=="masella"}
    common=hm["common_assets"]
    if not common or len(set(common))!=len(common):raise ValueError("invalid common assets")
    assets=[byid[k] for k in common]
    start,end=map(dt.datetime.fromisoformat,m["period"])
    if end-start!=dt.timedelta(hours=24) or any(x.utcoffset()!=dt.timedelta(0) for x in (start,end)):raise ValueError("axis")
    p=gs.SUPUESTOS["central"]
    report={"schema":"regional-masella-artificial-pack/1","source_manifest_sha256":pilot.sha(mr),
            "hydraulic_manifest_sha256":pilot.sha(hr),"common_assets":common,"period":m["period"],
            "models":{},"parameters":p,"calibrated":False,"operational":False,
            "note":"H9 artificial-only isolated patch sensitivity. Initially bare independent hypothetical 1500m2 patches; no overlap inference. 24h proportional water allocation, then artificial input zero by scenario. Natural precipitation and radiative flux deliberately excluded, not observed zero. Degree-hour melt, refreeze, runoff, compaction only; no wind redistribution, sublimation or full energy balance. Checkpoints from window start, not snow age. Missing thermodynamics invalidate trajectory, no extrapolation."}
    dem=terrain.DEM(terrain.ROOT)
    for model,r in m["models"].items():
        if Path(r["file"]).name!=r["file"]:raise ValueError("unsafe filename")
        raw=(src/r["file"]).read_bytes()
        if pilot.sha(raw)!=r["sha256"]:raise ValueError("weather digest")
        q=json.loads(raw);loc=[q[k] for k in ("latitude","longitude","elevation")]
        if loc!=r["location"]:raise ValueError("location")
        row,levels=base.normalize(q,model)
        profiles={k:{float(az):v for az,v in m["sx_profiles"][k].items()} for k in common}
        for a in assets:
            k=a["id"]
            if base.screen(a,loc,dem)["blockers"] or base.diagnose(row,levels,a,start,end,profiles[k])["windows"]!=r["assets"][k]["windows"]:raise ValueError("asset replay mismatch")
        demands=[list(x) for x in zip(*(hyd.hourly(row,levels,a,profiles[a["id"]],start,p) for a in assets))]
        results={}
        for case,d in hm["models"][model]["central"]["hypothetical"].items():
            replay=hyd.delivery(demands,d["config"],p)
            if replay!=d:raise ValueError("hydraulic replay mismatch")
            results[case]=simulate(row,levels,assets,start,demands,replay,p)
        report["models"][model]=results
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({"schema":report["schema"],"models":report["models"]},ensure_ascii=False,allow_nan=False))

def selftest():
    assert allocate([1.,3.],2.)==[.5,1.5]
    assert allocate([0.,0.],0.)==[0.,0.]
    try:allocate([1.],2.)
    except ValueError:pass
    else:raise AssertionError("excess allocation")
    s,f=pack.advance((0.,0.,0.),-5.,-6.,0.,0.,10.,natural_swe_mm=0.)
    close(s[0]+s[1]+f["runoff_mm"],10.)
    print("Artificial snowpack coupling selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("native"))
    p.add_argument("--hydraulic",type=Path,default=Path("hydraulic"))
    p.add_argument("--out",type=Path,default=Path("regional-masella-artificial-pack"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.source,a.hydraulic,a.out)
