#!/usr/bin/env python3
"""Paired natural/artificial H9 sensitivity on newly captured unique native nodes."""
import argparse
import datetime as dt
import json
from pathlib import Path
import regional_grid_masella_unique_node as unique
import regional_grid_masella_per_asset as per
import regional_grid_masella_native as base
import regional_grid_directional_sx as pilot
import regional_grid_masella_hydraulic as hyd
import regional_grid_masella_artificial_pack as art
import regional_grid_terrain_solar as terrain
import regional_grid_vertical_bracket as vert
import geo05_microclima as geo
import geo05_simulador as gs
import alp_snowpack as pack

MODES=("natural","artificial","combined")

def advance_modes(states,t,tw,pr,art_mm):
    if not all(pack.finite(v) for v in (t,tw,pr,art_mm)) or min(pr,art_mm)<0:
        raise ValueError("invalid forcing")
    return {k:pack.advance(states[k],t,tw,pr if k!="artificial" else 0.,0.,
                           art_mm if k!="natural" else 0.)
            for k in MODES}

def simulate(assets,forcing,demands,delivery,p):
    area=p["area_influencia_m2"]
    if p["rho_prod"]!=pack.P["rho_prod"] or delivery["state"]!="HYPOTHETICAL":
        raise ValueError("incompatible pack or delivery")
    states=[{k:(0.,0.,0.) for k in MODES} for a in assets]
    totals=[{k:{"input_kg":0.,"runoff_kg":0.,"natural_solid_input_kg":0.,"artificial_input_kg":0.} for k in MODES} for a in assets]
    result={};last=None;residual=0.;alive=True
    for h in range(1,73):
        fs=forcing[h-1]
        if not alive or any(v is None for v in fs):
            alive=False
            if h in (24,48,72):result[str(h)]={"state":"UNKNOWN_MISSING_FORCING"}
            continue
        mass=[0.]*len(assets)
        if h<=24:
            d=delivery["hourly"][h-1]
            mass=[q*1000*p["eta"] for q in art.allocate(demands[h-1],d["delivered_m3"])]
            art.close(sum(mass),d["deposited_mass_kg_assumed"])
        for j,(t,tw,pr) in enumerate(fs):
            v=advance_modes(states[j],t,tw,pr,mass[j]/area)
            for k,(s,f) in v.items():
                states[j][k]=s;x=totals[j][k]
                x["input_kg"]+=(f["natural_mm"]+f["rain_mm"]+f["art_mm"])*area
                x["runoff_kg"]+=f["runoff_mm"]*area
                x["natural_solid_input_kg"]+=f["natural_mm"]*area
                x["artificial_input_kg"]+=f["art_mm"]*area
                art.close(x["input_kg"],(s[0]+s[1])*area+x["runoff_kg"])
                residual=max(residual,abs(f["mass_residual_mm"]))
        snap={"state":"CONDITIONAL","hour":h,"modes":{}}
        for k in MODES:
            ds=[s[k][2]*100 for s in states]
            sums={f:sum(v[k][f] for v in totals) for f in totals[0][k]}
            solid=sum(s[k][0]*area for s in states);liq=sum(s[k][1]*area for s in states)
            art.close(sums["input_kg"],solid+liq+sums["runoff_kg"])
            snap["modes"][k]={**sums,"solid_kg":solid,"liquid_kg":liq,
                              "depth_range_cm":[min(ds),max(ds)],"depth_mean_cm":sum(ds)/len(ds)}
        n=snap["modes"]["natural"];c=snap["modes"]["combined"]
        snap["combined_minus_natural_retained_kg"]=c["solid_kg"]+c["liquid_kg"]-n["solid_kg"]-n["liquid_kg"]
        last=snap
        if h in (24,48,72):result[str(h)]=snap
    return {"checkpoints":result,"last_complete":last,"max_mass_residual_mm":residual}

def run(mapping_dir,source,out):
    mr=(mapping_dir/"manifest.json").read_bytes();m=json.loads(mr)
    ur=(source/"manifest.json").read_bytes();u=json.loads(ur)
    if m["schema"]!="regional-masella-native-per-asset/1" or u["schema"]!="regional-masella-unique-node/1" or u["source_manifest_sha256"]!=pilot.sha(mr) or u["period"]!=m["period"]:raise ValueError("source lineage")
    osm=pilot.grid.ROOT/"docs/datos/innivacion/osm"
    if pilot.sha((osm/"masella-canones-relieve.csv").read_bytes())!=m["inventory_sha256"]:raise ValueError("inventory digest")
    if pilot.sha((terrain.ROOT/"manifest.json").read_bytes())!=m["terrain_manifest_sha256"]:raise ValueError("terrain digest")
    for manifest in (m,u):
        for f,h in manifest["terrain_tile_sha256"].items():
            if pilot.sha((terrain.ROOT/f).read_bytes())!=h:raise ValueError("tile digest")
    byid={a["id"]:a for a in geo.leer_activos(osm) if a["estacion"]=="masella"}
    common=u["common_complete_assets"]
    if not common or len(set(common))!=len(common):raise ValueError("no common assets")
    assets=[byid[k] for k in common]
    start,end=map(dt.datetime.fromisoformat,u["period"])
    if end-start!=dt.timedelta(hours=24) or any(t.utcoffset()!=dt.timedelta(0) for t in (start,end)):raise ValueError("invalid axis")
    p=gs.SUPUESTOS["central"];nominal=len(assets)*3.6*p["q_nom_ls"]
    report={"schema":"regional-masella-combined-pack/1","mapping_manifest_sha256":pilot.sha(mr),"weather_manifest_sha256":pilot.sha(ur),
            "period":u["period"],"common_assets":common,"parameters":p,"models":{},"cycle_utc":None,"calibrated":False,"operational":False,
            "note":"Paired H9 shadow sensitivity on independent hypothetical 1500m2 patches, initially bare. Native precipitation amount repeated at mapped asset; phase is local Tw partition, not provider SWE or local observation. No orographic precipitation adjustment, radiation, wind redistribution or sublimation. Production only first 24h; synthetic initially full reservoir, no refill, proportional allocation. Differences between combined and natural are marginal scenario differences, not tracer attribution. Patches may overlap; aggregate masses are bookkeeping, not resort production."}
    dem=terrain.DEM(terrain.ROOT)
    for model,r in u["models"].items():
        if r["state"]!="DIAGNOSTIC" or dt.datetime.fromisoformat(r["retrieved_at"])>=start:raise ValueError("source admission")
        if Path(r["file"]).name!=r["file"]:raise ValueError("unsafe filename")
        raw=(source/r["file"]).read_bytes()
        if pilot.sha(raw)!=r["sha256"]:raise ValueError("weather digest")
        expected=[tuple(n) for n in r["requested_nodes"]]
        nodes=unique.match(expected,per.unpack(raw,len(expected)))
        norm={n:per.canonical(q,model) for n,q in nodes.items()}
        if {tuple(x["location"]):x["normalized_sha256"] for x in r["node_hashes"]}!={n:v[2] for n,v in norm.items()}:raise ValueError("normalized hash")
        mp=unique.mapping(mapping_dir,m,model,byid)
        fs=[];ds=[]
        for a in assets:
            k=a["id"];saved=r["assets"][k];loc=tuple(saved["location"])
            row,levels,h=norm[loc]
            if mp[k]!=loc or h!=saved["hourly_sha256"] or base.screen(a,loc,dem)["blockers"]:raise ValueError("asset lineage")
            profile={float(az):x for az,x in m["sx_profiles"][k].items()}
            if base.diagnose(row,levels,a,start,end,profile)["windows"]!=saved["windows"]:raise ValueError("window mismatch")
            ds.append(hyd.hourly(row,levels,a,profile,start,p))
            ix={t:i for i,t in enumerate(row["hourly"]["time"])};series=[]
            for h in range(1,73):
                t=(start+dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
                i=ix.get(t)
                if i is None:series.append(None);continue
                v,_=vert.local_bracket(row,i,a["z"],levels)
                pr=row["hourly"]["precipitation"][i]
                series.append((v["t_c"],v["tw_c"],pr) if v is not None and pack.finite(pr) and pr>=0 else None)
            fs.append(series)
        demands=[list(x) for x in zip(*ds)];forcing=[list(x) for x in zip(*fs)]
        cases={}
        for frac in (.25,.5,1.):
            config={"capacity_m3":8*nominal,"initial_storage_m3":8*nominal,"refill_m3h":0.,"max_outflow_m3h":frac*nominal,"head_m":100.,"efficiency":.7}
            delivery=hyd.delivery(demands,config,p)
            cases[str(frac)]={"hydraulic":delivery,"pack":simulate(assets,forcing,demands,delivery,p) if delivery["state"]=="HYPOTHETICAL" else None}
        report["models"][model]=cases
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({"schema":report["schema"],"common_assets":len(common),"models":{m:{k:{"water_m3":v["hydraulic"]["water_m3"],"pack":v["pack"]} for k,v in cases.items()} for m,cases in report["models"].items()}},ensure_ascii=False,allow_nan=False))

def selftest():
    s={k:(0.,0.,0.) for k in MODES}
    v=advance_modes(s,-5.,-6.,5.,10.)
    assert v["natural"][0][0]==5 and v["artificial"][0][0]==10 and v["combined"][0][0]==15
    for k,(state,f) in v.items():art.close(f["natural_mm"]+f["rain_mm"]+f["art_mm"],state[0]+state[1]+f["runoff_mm"])
    print("Combined natural/artificial snowpack selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--mapping",type=Path,default=Path("per-asset"))
    p.add_argument("--source",type=Path,default=Path("unique"))
    p.add_argument("--out",type=Path,default=Path("regional-masella-combined-pack"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.mapping,a.source,a.out)
