#!/usr/bin/env python3
"""Conservative preferential connectivity state and limited face-flux sensitivity.
A closure hypothesis, not a calibrated pore-network model or Richards solver."""
import argparse
import json
import math
from datetime import datetime,timedelta
from pathlib import Path
import geo_obs_wfj_continuous_memory as m
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_spring_preferential as p
import geo_obs_wfj_dual_spatial as sp
import geo_obs_wfj_dual_domain_march as d
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_geometry_ground as g
import geo_obs_h11_hydraulic_skin as h
from alp_h11_layer_enthalpy import diagnose,geometry,WATER_DENSITY
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_spatial_operator import canonical,sha

KEY="preferential_connectivity"
TAU=1800.
CLOSE_ICE_VOL=.02
K_FLOOR=.05

def conn(x):
    v=x[KEY]
    if not math.isfinite(v) or not 0<=v<=1:raise ValueError("connectivity domain")
    return v

def evolve(c,sat,dt,ice_gain,depth):
    # Opening driven by wetness, closure by incremental refrozen volume.
    # Dry zero-flux intervals retain memory if no further freezing occurs.
    if not 0<=c<=1 or not 0<=sat<=1 or dt<0 or ice_gain<0 or depth<=0:
        raise ValueError("connectivity evolution domain")
    opened=1-(1-c)*math.exp(-sat*dt/TAU)
    return opened*math.exp(-ice_gain/(ICE_DENSITY*depth*CLOSE_ICE_VOL))

def transform(before,after,dt=0.,*,thermal=False):
    if len(before)!=len(after):raise ValueError("metadata geometry")
    out=[]
    for a,b in zip(before,after):
        x,y=diagnose(a),diagnose(b);ice=max(0.,y["ice_kg_m2"]-x["ice_kg_m2"])
        if thermal:ice=min(ice,max(0.,x["liquid_kg_m2"]-y["liquid_kg_m2"]))
        sat=max(0.,min(1.,d.saturation(b)))
        out.append({**b,KEY:evolve(conn(a),sat,dt,ice,b["depth_m"])})
    return out

def thermal_transform(before,after):
    return transform(before,after,thermal=True)

def remesh(layers):
    out=list(layers);events=[]
    while len(out)>1 and out[0]["depth_m"]<g.MIN_DEPTH:
        a,b=out[:2];q,ev=g.merge_top([a,b])
        if len(q)!=1:raise ArithmeticError("top remesh")
        merged=q[0];value=(conn(a)*a["depth_m"]+conn(b)*b["depth_m"])/merged["depth_m"]
        merged={**merged,KEY:value}
        if abs(conn(merged)*merged["depth_m"]-conn(a)*a["depth_m"]-conn(b)*b["depth_m"])>1e-12:
            raise ArithmeticError("connectivity depth integral")
        events.extend({**x,"connectivity_after":value} for x in ev);out=[merged,*out[2:]]
    return out,events

def minmod(a,b):
    return math.copysign(min(abs(a),abs(b)),a) if a*b>0 else 0.

def faces(layers,limited):
    # Reconstruct donor saturation at its basal face, on nonuniform centres.
    # Bound to local old-state extrema. First/last cells use first order.
    z=[x["depth_m"] for x in layers];v=[max(0.,min(1.,d.saturation(x))) for x in layers]
    out=list(v)
    if limited:
        for i in range(1,len(v)-1):
            a=(v[i]-v[i-1])/(.5*(z[i-1]+z[i]))
            b=(v[i+1]-v[i])/(.5*(z[i]+z[i+1]))
            q=v[i]+.5*z[i]*minmod(a,b)
            out[i]=max(min(v[i-1:i+2]),min(max(v[i-1:i+2]),q))
    return out

def pref_route(layers,dt,k,limited,dynamic):
    old=[diagnose(x) for x in layers];new=[dict(x) for x in layers]
    se=faces(layers,limited);flow=[0.]*len(layers)
    for i in reversed(range(len(layers))):
        multiplier=K_FLOOR+(1-K_FLOOR)*conn(layers[i]) if dynamic else 1.
        q=min(old[i]["liquid_kg_m2"],WATER_DENSITY*k*multiplier*se[i]*dt)
        if i+1<len(layers):q=min(q,d.capacity(new[i+1]))
        new[i]=d.change(new[i],-q)
        if i+1<len(layers):new[i+1]=d.change(new[i+1],q)
        flow[i]=q
    geometry(new)
    m0,e0=h.totals(layers);m1,e1=h.totals(new)
    if abs(m1-m0+flow[-1])>1e-8 or abs(e1-e0+h.LF*flow[-1])>1e-5:
        raise ArithmeticError("preferential face closure")
    return new,flow[-1]

def router(limited,dynamic):
    def route(columns,pond,params,dt,inflow):
        f,_,km,kp,rm,rp,rate=params;areas=(1-f,f)
        if inflow!=0 or any(pond) or rp!=0 or rate!=0:raise ValueError("zero pond, zero preferential residual only")
        before=d.total(columns,areas,pond)
        matrix,_,rr=h.hydraulic(columns[0],dt,ksat=km,irreducible=rm,power=3.)
        pref,pr=pref_route(columns[1],dt,kp,limited,dynamic)
        mid=[matrix,pref];q=sp.lateral(mid,areas,dt,p.RATE);out=q["columns"]
        if dynamic:
            # One opening update per accepted hydraulic step. Both vertical
            # and lateral refreezing contribute; no double counting of ice.
            v=transform(columns[1],mid[1])
            out[1]=transform(v,out[1],dt)
        runoff=[rr*areas[0],pr*areas[1]]
        after=d.total(out,areas,pond)
        if abs(after[0]-before[0]+sum(runoff))>1e-8 or abs(after[1]-before[1]+h.LF*sum(runoff))>1e-5:
            raise ArithmeticError("coupled face closure")
        return out,list(pond),{"runoff":runoff,"lateral_net_mm":q["net_matrix_to_preferential_mm"],
            "lateral_refrozen_mm":q["refrozen_increment_mm"]}
    return route

def endpoint(columns,areas):
    out=p.endpoint(columns,areas)
    c=columns[1];values=[conn(x) for x in c]
    out[1]["connectivity"]={"min":min(values),"max":max(values),
        "depth_weighted_mean":math.fsum(conn(x)*x["depth_m"] for x in c)/math.fsum(x["depth_m"] for x in c),
        "basal":values[-1],"surface":values[0]}
    return out

def run(case,profiles,raw,files):
    p0=next(x for x in profiles["profiles"] if x["date"]=="20170330")
    state=p0["states"][0]
    if sha(files[p0["member"]])!=state["sha256"]:raise ValueError("profile identity")
    start=datetime.fromisoformat(state["fixed_utc_plus_one_label"]);end=start+timedelta(days=1)
    _,_,rows=s.observations(raw);seq,audit=m.forcing(rows,start,end)
    if any(v["PSUM"]!=0 for _,v in seq):raise ValueError("zero PSUM case")
    options={"FACE_34":(2,True,False,1.),"FACE_51":(3,True,False,1.),
             "MEMORY_OPEN":(1,False,True,1.),"MEMORY_CLOSED":(1,False,True,.25)}
    mesh,limited,dynamic,c0=options[case]
    layers=sp.refine([{**x,KEY:c0} for x in state["layers"]],mesh)
    context={"case":case,"mesh":mesh,"limited":limited,"dynamic":dynamic,"initial_connectivity":c0,
        "opening_tau_s":TAU,"closure_ice_volume_fraction":CLOSE_ICE_VOL,"ksat_floor_fraction":K_FLOOR}
    q=e.replay(seq,start,layers,d.CASES["PREFERENTIAL_ISOLATED"],case,
        hydraulic_step=router(limited,dynamic),thermal_transform=thermal_transform if dynamic else None,
        remesh_fn=remesh,diagnostic_fn=endpoint,duration_seconds=86400,
        checkpoint_context=sha(canonical(context)),thermal_dt=15. if limited else 30.,
        hydraulic_cfl=.2 if limited else .4,hydraulic_budget=900000)
    if q["checkpoint"] is not None:
        for col in q["checkpoint"]["columns"]:
            for x in col:conn(x)
    return {"schema":"geo-obs-wfj-connectivity-face/0.1","source_sha256":sha(raw),"profile_sha256":state["sha256"],
        "context":context,"run":q,"forcing_audit":audit,
        "limitations":["Independent sensitivity; minmod basal face saturation only in preferential gravity flux. No pressure head or proof of higher-order convergence.",
            "Connectivity C is an intensive closure state, not measured physical channel density. Opening wetness timescale1800s, ice closure volume scale .02, conductivity floor .05 are unfitted. Dry no-flow preserves state absent freezing. Thermal freezing proxy excludes simultaneous mass/phase ambiguity.",
            "Depth-weighted conservative metadata remap only, not physically resolved channel topology; C does not add water, ice or energy.",
            "Fixed initial profile and observed forcing; no tuning to LYSI. Spatial comparison with previous 34/51 cases on matched time/CFL; no operational skill."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert evolve(.25,0.,1800.,0.,.1)==.25
    assert evolve(.25,1.,1800.,0.,.1)>.25
    assert evolve(1.,0.,0.,ICE_DENSITY*.1*CLOSE_ICE_VOL,.1)==math.exp(-1.)
    # Same volume fraction refreezes in equal subcells: same closure response.
    assert abs(evolve(.8,.3,60.,.01,.1)-evolve(.8,.3,60.,.005,.05))<1e-12
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":h.LF*2,"conductivity_w_m_k":.2,KEY:1.}
    layers=[x,x,x]
    a,_,r=h.hydraulic(layers,.1,ksat=.005,irreducible=0.,power=1.)
    b,rr=pref_route(layers,.1,.005,False,False)
    assert a==b and r==rr
    assert faces(layers,True)==faces(layers,False)
    q={**x,"depth_m":.001,"mass_kg_m2":.25,"enthalpy_j_m2":h.LF*.01,KEY:.1}
    z,_=remesh([q,x])
    assert len(z)==1 and abs(conn(z[0])*.201-(.001*.1+.2))<1e-12

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path);a.add_argument("--case",choices=("FACE_34","FACE_51","MEMORY_OPEN","MEMORY_CLOSED"));a.add_argument("--spring")
    a.add_argument("--archive");a.add_argument("--instruments");a.add_argument("--self-test",action="store_true");args=a.parse_args()
    if args.self_test:self_test();return
    if not args.out or not args.case:a.error("--out and --case required")
    _,files=s.original(args.instruments);out=run(args.case,p.frozen(args.spring),s.source(args.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with args.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ connectivity",args.case,{k:v for k,v in out["run"].items() if k not in ("points","last_columns","checkpoint","remesh_events")})
    print("WFJ connectivity receipt",out["sha256_receipt"])
if __name__=="__main__":main()
