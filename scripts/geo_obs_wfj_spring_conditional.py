#!/usr/bin/env python3
"""Spring manual-profile conditional closure and paired H11 retrospective replay.
No future profile assimilation, no certified drainage interval or GPR score."""
import argparse
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_nocturnal_shadow as n
import geo_obs_wfj_sno_geometry_ground as g
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_h11_hydraulic_skin as h
from geo_obs_h11_stratified_ssa import properties
from geo_obs_h11_mass_exchange import totals, COEFFICIENT
from alp_h10_atmosphere_snow import advance as h10
from alp_surface_energy import Pack, CI, LF
from geo05_snow_density_volume import ICE_DENSITY
from alp_h11_layer_enthalpy import diagnose, geometry, WATER_DENSITY
from geo_obs_spatial_operator import canonical,sha

DATES=("20170328","20170330","20170404")
# Fixed hypotheses declared before execution, not inferred SSA from grain size.
MODES=("GRAVITY","PENETRATION","SSA_ENTRY","COMBINED")
HOURS=24
MAX_STEPS=40000

def reconstruct(raw,edge,theta):
    root=ET.fromstring(raw);m=root.find(".//c:SnowProfileMeasurements",s.NS)
    stamp=root.findtext(".//c:recordTime/c:TimeInstant/c:timePosition",namespaces=s.NS)
    if m is None or m.get("dir")!="top down" or not stamp:raise ValueError("profile identity")
    t=datetime.fromisoformat(stamp)
    if t.utcoffset() is None:raise ValueError("CAAML time")
    height=s.number(m,"c:profileDepth","cm")/100
    swe=s.number(m,"c:snowPackCond/c:hS/c:Components/c:waterEquivalent","kgm-2")
    den=[(s.number(x,"c:depthTop","cm")/100,s.number(x,"c:thickness","cm")/100,s.number(x,"c:density","kgm-3")) for x in m.findall("c:densityProfile/c:Layer",s.NS)]
    tp=[(s.number(x,"c:depth","cm")/100,s.number(x,"c:snowTemp","degC")) for x in m.findall("c:tempProfile/c:Obs",s.NS)]
    if not den or not tp or any(b[0]<=a[0] for a,b in zip(tp,tp[1:])) or any(not -50<=v<=0 for _,v in tp):
        raise ValueError("temperature support")
    cursor=0.
    for a,z,rho in den:
        if abs(a-cursor)>1e-8 or not z>0 or not 0<rho<ICE_DENSITY:raise ValueError("density gap not solely basal")
        cursor=a+z
    gap=height-cursor;measured=math.fsum(z*rho for _,z,rho in den)
    if not 0<gap<=.05+1e-9:raise ValueError("unsupported basal gap")
    rho=(swe-measured)/gap
    if not 0<rho<ICE_DENSITY:raise ValueError("SWE closure infeasible")
    den.append((cursor,gap,rho))
    # Missing endpoints never treated as measured. NEAREST and ZERO_BOUNDARY
    # are distinct sensitivities, with exact interior measured knots unchanged.
    missing=[tp[0][0],height-tp[-1][0]]
    knots=list(tp)
    if missing[0]>1e-9:knots.insert(0,(0.,tp[0][1] if edge=="NEAREST" else 0.))
    if missing[1]>1e-9:knots.append((height,tp[-1][1] if edge=="NEAREST" else 0.))
    edges=sorted({round(x,10) for x in [0.,height,*[a for a,_,_ in den],*[a+z for a,z,_ in den],*[a for a,_ in knots]]})
    layers=[];provenance=[]
    for a,b in zip(edges,edges[1:]):
        z=b-a;mid=(a+b)/2
        density=next(rr for x,l,rr in den if x-1e-9<=mid<=x+l+1e-9)
        temp=s.interp(knots,mid)
        mass=density*z
        # Only a genuinely observed, isothermal 0 C interval admits conditional liquid.
        isothermal=any(x<=a+1e-9 and b<=y+1e-9 and u==v==0 for (x,u),(y,v) in zip(tp,tp[1:]))
        liquid=WATER_DENSITY*theta*z if isothermal else 0.
        q={"depth_m":z,"mass_kg_m2":mass,"enthalpy_j_m2":mass*CI*temp if liquid==0 else LF*liquid,
           "conductivity_w_m_k":s.conductivity((mass-liquid)/z)}
        geometry([q]);layers.append(q)
        provenance.append({"depth_top_m":a,"depth_bottom_m":b,"density_inferred":mid>=cursor,
                           "temperature_inferred":mid<tp[0][0] or mid>tp[-1][0],"initial_liquid_mm":liquid})
    geometry(layers)
    if abs(totals(layers)[0]-swe)>1e-8 or abs(math.fsum(x["depth_m"] for x in layers)-height)>1e-8:
        raise ArithmeticError("SWE/depth closure")
    return {"record_time":stamp,"utc":t.astimezone(s.LOCAL).astimezone(__import__("datetime").timezone.utc).isoformat(),
        "fixed_utc_plus_one_label":t.astimezone(s.LOCAL).replace(tzinfo=None).isoformat(),
        "height_m":height,"declared_swe_mm":swe,"measured_density_integral_mm":measured,
        "basal_gap_m":gap,"inferred_basal_density_kg_m3":rho,
        "swe_rounding_sensitivity_density_plus_minus":.5/gap,
        "temperature_unmeasured_top_bottom_m":missing,"edge_hypothesis":edge,"lwc_at_observed_zero_interval":theta,
        "initial_liquid_mm":math.fsum(x["initial_liquid_mm"] for x in provenance),
        "status":"CONDITIONAL_SWE_CLOSURE_NOT_FULLY_OBSERVED","sha256":sha(raw),"layers":layers,"provenance":provenance}

def ssa_route(layers,dt,*,cos_slope=1.):
    # Old-state gravity flux plus a dry-receiver suction entry gate.
    # alpha scales with assumed pore radius (inverse SSA); no full pressure-gradient solver.
    old=[diagnose(x) for x in layers];new=[dict(x) for x in layers];props=[];alphas=[];depth=0.
    for x,d in zip(layers,old):
        z=x["depth_m"];ssa=50. if depth+z/2<.30 else 10.;depth+=z
        alpha=10.*30./ssa;alphas.append(alpha)
        props.append(properties(d["ice_kg_m2"]/z,ssa,d["liquid_kg_m2"]/(WATER_DENSITY*z),alpha=alpha))
    flows=[0.]*len(layers)
    for i in reversed(range(len(layers))):
        x=layers[i];p=props[i]
        mobile=max(0.,old[i]["liquid_kg_m2"]-.02*x["depth_m"]*WATER_DENSITY)
        q=min(mobile,WATER_DENSITY*p["k_m_s"]*cos_slope*dt)
        if i+1<len(layers):
            if props[i+1]["se"]==0 and (p["head_m"] is None or p["head_m"]<-1/alphas[i+1]):q=0.
            q=min(q,diagnose(new[i+1])["air_volume_m3_m2"]*ICE_DENSITY)
            new[i+1]["mass_kg_m2"]+=q;new[i+1]["enthalpy_j_m2"]+=LF*q
        new[i]["mass_kg_m2"]-=q;new[i]["enthalpy_j_m2"]-=LF*q;flows[i]=q
    geometry(new)
    m,e=totals(new);m0,e0=totals(layers)
    if abs(m-m0+flows[-1])>1e-8 or abs(e-e0+LF*flows[-1])>1e-5:raise ArithmeticError("SSA entry closure")
    return new,flows,flows[-1]

def penetrate(layers,flux,dt,beta=20.):
    # 0.10*ISWR is already net absorbed budget, taken from skin's default .20.
    # Transmitted remainder exits snow, not silently deposited at bottom.
    remaining=flux*dt;out=[];absorbed=[]
    for x in layers:
        q=remaining*(-math.expm1(-beta*x["depth_m"]))
        out.append({**x,"enthalpy_j_m2":x["enthalpy_j_m2"]+q});absorbed.append(q);remaining-=q
    geometry(out)
    if abs(math.fsum(absorbed)+remaining-flux*dt)>1e-8:raise ArithmeticError("shortwave closure")
    return out,math.fsum(absorbed),remaining

def replay(seq,start,initial,mode,phase,limit_dt):
    layers=[dict(x) for x in initial];m0,e0=totals(layers)
    p=Pack(m0,0.,-e0) if e0<=0 and all(diagnose(x)["liquid_kg_m2"]==0 for x in layers) else None
    h10_status="COMPLETE" if p else "OUTSIDE_DRY_H10_INITIAL_STATE"
    elapsed=0.;steps=0;status="COMPLETE";reason=None;points=[];external=[];mass=[];drain=[];through=[];swabs=[]
    end=start+timedelta(hours=HOURS)
    penetrates=mode in ("PENETRATION","COMBINED");ssa=mode in ("SSA_ENTRY","COMBINED")
    a0=.10 if penetrates else .20
    first=seq[0][1]["TSS"];persist=None if first is None else first-273.15
    for (ta,a),(tb,b) in zip(seq,seq[1:]):
        if ta>=end:break
        lo=max(ta,start);hi=min(tb,end);duration=(hi-lo).total_seconds()
        if not s.valid(a) or not s.valid(b):
            status="FORCING_REJECTED";reason={"left":ta.isoformat(),"right":tb.isoformat()};break
        fa,fb=n.exact_forcing(a,2540.),n.exact_forcing(b,2540.);t=0.
        while duration-t>1e-8:
            new,_=g.merge_top(layers);_,_,lim=geometry(new)
            dt=min(duration-t,limit_dt,.5*lim if lim is not None else limit_dt)
            if dt<1e-5 or steps>=MAX_STEPS:
                status="STEP_BUDGET_OR_STIFFNESS";break
            f=((lo-ta).total_seconds()+t+dt/2)/1800
            met={k:fa[k]+(fb[k]-fa[k])*f for k in fa}
            sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*f;lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
            precip=b["PSUM"]*dt/1800
            # Explicit end-label PSUM hypothesis; no observed phase and no runoff time score.
            q=h.step(new,met,sw,lw,precip*phase,precip*(1-phase),dt,absorptivity=a0,routing=ssa_route if ssa else None)
            if q["status"]!="COMPLETE":
                status=q["status"];reason={"left":ta.isoformat(),"elapsed_seconds":elapsed};break
            try:
                next_layers,absorbed,transmitted=penetrate(q["layers"],.1*sw,dt) if penetrates else (q["layers"],0.,0.)
            except ValueError:
                status="PENETRATION_PHASE_REJECTED";break
            if h10_status=="COMPLETE":
                if precip>0 or p.ice<=0 or p.liquid>0:
                    h10_status="OUTSIDE_DRY_H10_DOMAIN"
                else:
                    try:
                        candidate,ledger=h10(p,**met,transfer_coefficient=COEFFICIENT,sw=sw,lw=lw,albedo=.8,ground=0.,dt=dt)
                        if candidate.ice<=0 or candidate.liquid>0 or ledger["melt_kg_m2"]>0:h10_status="DRY_PHASE_BOUNDARY"
                        else:p=candidate
                    except ValueError:h10_status="H10_REJECTED"
            layers=next_layers;external.append(q["external_j_m2"]+absorbed);mass.append(q["vapor"]+precip)
            drain.append(q["runoff"]);swabs.append(absorbed);through.append(transmitted)
            t+=dt;elapsed+=dt;steps+=1
        if status!="COMPLETE":break
        if hi==tb:
            sk=h.skin(layers,fb,b["ISWR"],b["ILWR"],1.,absorptivity=a0)
            obs=b["TSS"]
            points.append({"utc":s.utc(tb),"obs_tss_c":None if obs is None else obs-273.15,
                "h11_c":sk["skin_c"] if sk else None,"h10_c":-p.cold/(p.ice*CI) if h10_status=="COMPLETE" else None,
                "persistence_c":persist,"raw_lysi":b["LYSI"],"raw_psum":b["PSUM"],
                "runoff_cumulative_mm":math.fsum(drain),"bulk_liquid_mm":math.fsum(diagnose(x)["liquid_kg_m2"] for x in layers)})
    m,e=totals(layers);rr=math.fsum(drain)
    mr=m-m0-math.fsum(mass)+rr;er=e-e0-math.fsum(external)
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("spring closure")
    common=[x for x in points if all(x[k] is not None for k in ("obs_tss_c","h11_c","h10_c","persistence_c"))]
    return {"mode":mode,"phase_snow_fraction":phase,"dt_max":limit_dt,"status":status,"rejection":reason,
        "h10_status":h10_status,"elapsed_seconds":elapsed,"steps":steps,"runoff_mm":rr,
        "mass_residual":mr,"energy_residual":er,"penetration_absorbed_j_m2":math.fsum(swabs),
        "penetration_transmitted_j_m2":math.fsum(through),"points":points,
        "common_h10_h11_persistence":{k:s.metric([(x[k],x["obs_tss_c"]) for x in common]) for k in ("h11_c","h10_c","persistence_c")},
        "h11_available":s.metric([(x["h11_c"],x["obs_tss_c"]) for x in points if x["h11_c"] is not None and x["obs_tss_c"] is not None])}

def run(raw,files):
    _,_,rows=s.observations(raw);result=[]
    for date in DATES:
        name=next(k for k in files if "TraditionalProfiles/"+date+"/" in k and k.endswith(".caaml"))
        states=[reconstruct(files[name],edge,theta) for edge,theta in (("NEAREST",0.),("ZERO_BOUNDARY",0.),("NEAREST",.02))]
        start=datetime.fromisoformat(states[0]["fixed_utc_plus_one_label"]);end=start+timedelta(hours=HOURS)
        left=max(t for t,_ in rows if t<=start);right=min(t for t,_ in rows if t>=end)
        seq=[(t,v) for t,v in rows if left<=t<=right]
        if len(seq) not in (49,50) or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):raise ValueError("bracket")
        shadow,_,audit=r.night_possible(seq)
        runs=[]
        # Common dry initial state, four independent physics variants; second
        # boundary/phase scenarios explicit, no retrospective case selection.
        for mode in MODES:
            q=replay(shadow,start,states[0]["layers"],mode,1.,30.);runs.append({"state":0,**q})
        for i in (1,2):
            q=replay(shadow,start,states[i]["layers"],"GRAVITY",1.,30.);runs.append({"state":i,**q})
        if any(v["PSUM"]>0 for _,v in seq):
            q=replay(shadow,start,states[0]["layers"],"GRAVITY",0.,30.);runs.append({"state":0,**q})
        q=replay(shadow,start,states[0]["layers"],"COMBINED",1.,15.);runs.append({"state":0,**q})
        maps=[{v["utc"]:v for v in x["points"] if v["h11_c"] is not None and v["obs_tss_c"] is not None} for x in runs[:4]]
        common=sorted(set.intersection(*(set(m) for m in maps)))
        scores={x["mode"]:s.metric([(m[t]["h11_c"],m[t]["obs_tss_c"]) for t in common]) for x,m in zip(runs[:4],maps)}
        pos=[{"utc":s.utc(t),"raw_lysi":v["LYSI"]} for t,v in seq if start<t<=end and v["LYSI"] is not None and v["LYSI"]>0]
        result.append({"date":date,"member":name,"states":states,"raw_positive_labels":pos,"night_extra_audit":audit,
            "records":len(seq),"runs":runs,"common_h11_labels":common,"common_h11_scores":scores})
        print("WFJ spring",date,[{k:v for k,v in x.items() if k not in ("points",)} for x in runs],flush=True)
    return {"schema":"geo-obs-wfj-spring-conditional/0.1","source_sha256":sha(raw),"profiles":result,
        "radar_original_inventory":{"raw_radargrams":False,"processed_height_file":"data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt",
            "source_readme_sha256":sha(files["readme_files/WaterFront_readme.txt"]),"file_members":len(files)},
        "limitations":["SWE-constrained basal density is inferred, not a local measurement. Missing T endpoints nearest/zero hypotheses; no future profiles.",
            "Fixed SSA 50/10 m2/kg by depth, VG suction entry on dry receiver plus gravity transport only. No full Richards or calibrated permeability.",
            "0.1 ISWR at skin + 0.1 ISWR exponential deposition (20 m-1), transmitted remainder leaves snow; same fixed albedo .8; not spectral radiative transfer.",
            "PSUM end-label and uniform intra-bin hypothesis; all snow/rain endpoints, no certified LYSI support. H10 dry domain abstains. No operational or physical validation."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-50*CI*2,"conductivity_w_m_k":.2}
    q,a,b=penetrate([x],10.,30.)
    assert abs(a+b-300)<1e-8 and abs(totals(q)[1]-totals([x])[1]-a)<1e-8
    q,f,o=ssa_route([x,x],30.)
    assert q==[x,x] and f==[0.,0.] and o==0.

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--archive")
    p.add_argument("--instruments");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    _,files=s.original(a.instruments);out=run(s.source(a.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ spring receipt",out["sha256_receipt"])
if __name__=="__main__":main()
