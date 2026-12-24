#!/usr/bin/env python3
"""Frozen January WFJ rain-geometry forensics, conservative thin-layer and ground sensitivities."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from pathlib import Path
import geo_obs_h11_hydraulic_skin as h
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_nocturnal_shadow as n
from geo_obs_spatial_operator import canonical,sha

ART=17358664783
ZIP="48dfcda6aea73042513dd427c35052ced2c4eefa4e169337bc1a839545cd1865"
PIN="d5c14868134dc01f18a576f8cb4a29240aef2b59a273d900e138592aaf2a0f40"
MIN_DEPTH=.0025  # source SNOWPACK INI minimum element thickness; not fitted to errors

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=24477 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        d=json.loads(z.read("wfj-sno-nocturnal-shadow.json"))
    digest=d.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(d))!=PIN:raise ValueError("receipt identity")
    return d

def merge_top(layers):
    """Only combine the thin surface element and its immediate neighbor.
    Preserve extensive mass, depth, enthalpy and series thermal resistance.
    This homogenizes stratigraphy; not a resolved ice lens or water bypass."""
    out=list(layers);events=[]
    while len(out)>1 and out[0]["depth_m"]<MIN_DEPTH:
        a,b=out[:2]
        depth=a["depth_m"]+b["depth_m"]
        q={"depth_m":depth,"mass_kg_m2":a["mass_kg_m2"]+b["mass_kg_m2"],
           "enthalpy_j_m2":a["enthalpy_j_m2"]+b["enthalpy_j_m2"],
           "conductivity_w_m_k":depth/(a["depth_m"]/a["conductivity_w_m_k"]+b["depth_m"]/b["conductivity_w_m_k"])}
        h.diagnose(q)
        old=h.totals(out);out=[q,*out[2:]];new=h.totals(out)
        if abs(old[0]-new[0])>1e-10 or abs(old[1]-new[1])>1e-7:raise ArithmeticError("merge closure")
        events.append({"old_top_depth_m":a["depth_m"],"neighbor_depth_m":b["depth_m"],"merged":q})
    return out,events

def soil_boundary(raw):
    head,data=raw.decode("ascii").split("[DATA]",1)
    hdr=dict(tuple(x.strip() for x in l.split("=",1)) for l in head.splitlines() if "=" in l)
    names=hdr["fields"].split();rows=[l.split() for l in data.splitlines() if l.strip()]
    d=dict(zip(names[1:],map(float,rows[int(hdr["nSoilLayerData"])-1][1:])))
    if not (d["Layer_Thick"]>0 and d["Conduc_S"]>0):raise ValueError("soil boundary")
    return {"temperature_c":d["T"]-273.15,"soil_half_resistance_m2_k_w":d["Layer_Thick"]/(2*d["Conduc_S"]),
            "raw_top_soil_fields":d,"origin":"fixed initial SNO upper soil node; not a prognostic soil model"}

def ground(layers,b):
    x=layers[-1];t=h.diagnose(x)["temperature_c"]
    return (b["temperature_c"]-t)/(b["soil_half_resistance_m2_k_w"]+x["depth_m"]/(2*x["conductivity_w_m_k"]))

def scaled(layers,mass):
    factor=mass/h.totals(layers)[0];out=[]
    for a in layers:
        d=h.diagnose(a)
        q={**a,"mass_kg_m2":a["mass_kg_m2"]*factor,"enthalpy_j_m2":a["enthalpy_j_m2"]*factor,
           "conductivity_w_m_k":s.conductivity(d["ice_kg_m2"]*factor/a["depth_m"])}
        h.diagnose(q);out.append(q)
    if abs(h.totals(out)[0]-mass)>1e-9:raise ArithmeticError("mass scale")
    return out

def replay(seq,initial,dt,phase,case,boundary):
    orig=s.step;origgeom=h.geometry;origadvance=h.advance
    events=[];fails=[];grounds=[];calls=0
    def traced_geom(layers):
        try:return origgeom(layers)
        except ValueError as exc:
            bad=[]
            for i,l in enumerate(layers):
                try:h.diagnose(l)
                except ValueError as e:bad.append({"layer":i,"state":l,"reason":str(e)})
            fails.append({"stage":"geometry","reason":str(exc),"invalid_layers":bad})
            raise
    def traced_advance(layers,**kw):
        q=origadvance(layers,**kw)
        if q["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM":fails.append({"stage":"advance","diagnostic":q})
        return q
    def wrapper(layers,met,sw,lw,snow,rain,seconds):
        nonlocal calls
        calls+=1
        state=layers
        if case!="LEGACY":
            state,e=merge_top(state)
            events.extend({"step":calls,**v} for v in e)
        if case in ("DYNAMIC_K","GROUND","GROUND_MASS"):
            state=[{**a,"conductivity_w_m_k":s.conductivity(h.diagnose(a)["ice_kg_m2"]/a["depth_m"])} for a in state]
        qg=ground(state,boundary) if case in ("GROUND","GROUND_MASS") else 0.
        q=orig(state,met,sw,lw,snow,rain,seconds,ground_flux_w_m2=qg)
        if q["status"]=="COMPLETE":grounds.append(qg*seconds)
        else:
            top=state[0];d=h.diagnose(top)
            fails.append({"stage":"step","step":calls,"status":q["status"],"forcing":met,
              "rain_kg_m2":rain,"snow_kg_m2":snow,"dt_seconds":seconds,"top":top,"top_phase":d,
              "ice_volume_fraction":d["ice_kg_m2"]/(h.ICE_DENSITY*top["depth_m"])})
        return q
    s.step=wrapper;h.geometry=traced_geom;h.advance=traced_advance
    try:q=s.replay(seq,initial,dt,phase,forcing_fn=n.exact_forcing)
    finally:s.step=orig;h.geometry=origgeom;h.advance=origadvance
    return {"case":case,"initial_swe_mm":h.totals(initial)[0],"initial_layers":len(initial),
        "ground_energy_j_m2":math.fsum(grounds),"remesh_events":events,"rejections":fails,"result":q}

def run(raw,files,old):
    layers,_,_=s.parse_sno(files[s.SNO])
    if not any("MINIMUM_L_ELEMENT" in l and "=\t0.0025" in l for l in files[s.INI].decode().splitlines()):
        raise ValueError("minimum thickness source")
    boundary=soil_boundary(files[s.SNO])
    _,_,rows=s.observations(raw);idx={t:i for i,(t,_) in enumerate(rows)}
    seq,_=n.night_copy(rows[idx[s.START]:idx[s.START]+49])
    out=[]
    for item in old["results"]:
        prev=item["new"];dt=prev["dt_seconds"];phase=prev["phase_snow_fraction"]
        trace=replay(seq,layers,dt,phase,"LEGACY",boundary)
        if trace["result"]!=prev:raise ValueError("legacy replay changed")
        out.append(trace)
        for case in ("REMESH","DYNAMIC_K","GROUND"):
            out.append(replay(seq,layers,dt,phase,case,boundary))
    # Non-colocated nominal daily SWE values used only as fixed sensitivity magnitudes.
    for mass in (110.,109.9,113.63,144.4):
        out.append(replay(seq,scaled(layers,mass),30,1.,"GROUND_MASS",boundary))
    obs0=seq[0][1]["TSS"]-273.15
    for q in out:
        p=[x for x in q["result"]["points"] if x["skin_c"] is not None and x["obs_tss_c"] is not None]
        q["nominal_tss"]=s.metric([(x["skin_c"],x["obs_tss_c"]) for x in p])
        q["nominal_persistence"]=s.metric([(obs0,x["obs_tss_c"]) for x in p])
    # Full-common support across each dt/phase group, not model-specific selection.
    common=[]
    for dt in (30,15):
        for phase in (1.,.5,0.):
            group=[q for q in out if q["case"]!="GROUND_MASS" and q["result"]["dt_seconds"]==dt and q["result"]["phase_snow_fraction"]==phase]
            maps=[{x["utc"]:x for x in q["result"]["points"] if x["skin_c"] is not None and x["obs_tss_c"] is not None} for q in group]
            labels=sorted(set.intersection(*(set(m) for m in maps)))
            common.append({"dt_seconds":dt,"phase_snow_fraction":phase,"common":len(labels),
                "scores":{q["case"]:s.metric([(m[t]["skin_c"],m[t]["obs_tss_c"]) for t in labels]) for q,m in zip(group,maps)},
                "persistence":s.metric([(obs0,maps[0][t]["obs_tss_c"]) for t in labels])})
    return {"schema":"geo-obs-wfj-rain-geometry-ground-shadow/0.1","source_sha256":sha(raw),"previous_receipt":PIN,
       "boundary":boundary,"minimum_surface_depth_m":MIN_DEPTH,"runs":out,"common_support":common,
       "limitations":["Thin-layer merge conserves bulk enthalpy, mass, geometry and series resistance but removes internal stratigraphy; not ice-lens physics.",
          "Density conductivity update and fixed soil node are alternative hypotheses, not observed conductivity or coupled soil heat storage.",
          "Nominal daily SWE values at different locations and times are sensitivity magnitudes only; not assimilated observations.",
          "No model-dependent precipitation phase selection, no runoff score, no operational promotion."],
       "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    a={"depth_m":.002,"mass_kg_m2":.2,"enthalpy_j_m2":-420.,"conductivity_w_m_k":.1}
    b={"depth_m":.02,"mass_kg_m2":4.,"enthalpy_j_m2":-8400.,"conductivity_w_m_k":.2}
    q,e=merge_top([a,b])
    assert len(q)==1 and len(e)==1 and abs(q[0]["depth_m"]-.022)<1e-12
    assert abs(q[0]["depth_m"]/q[0]["conductivity_w_m_k"]-(.002/.1+.02/.2))<1e-12
    assert abs(ground(q,{"temperature_c":0.,"soil_half_resistance_m2_k_w":.005})-1./(.005+.022/(2*q[0]["conductivity_w_m_k"])))<1e-8

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--archive")
    p.add_argument("--instruments");p.add_argument("--previous");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    _,files=s.original(a.instruments)
    d=run(s.source(a.archive),files,frozen(a.previous));d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    for x in d["runs"]:
        q=x["result"]
        print("WFJ geometry ground",x["case"],x["initial_swe_mm"],q["dt_seconds"],q["phase_snow_fraction"],q["status"],q["elapsed_seconds"],
            "merges",len(x["remesh_events"]),"ground_j",x["ground_energy_j_m2"],"closure",q["mass_residual"],q["energy_residual"],"TSS",x["nominal_tss"],"rejections",x["rejections"][:2])
    print("WFJ geometry common",d["common_support"])
    print("WFJ geometry receipt",d["sha256_receipt"])
if __name__=="__main__":main()
