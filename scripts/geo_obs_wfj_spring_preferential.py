#!/usr/bin/env python3
"""March30 cold-profile preferential entry shadow, with observed barrier locations.
Only existing meltwater is redistributed. No invented runoff or heat."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime,timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_dual_domain_march as d
import geo_obs_wfj_dual_spatial as sp
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_sno_initializer as s
import geo_obs_h11_hydraulic_skin as h
from geo_obs_h11_mass_exchange import totals
from alp_h11_layer_enthalpy import diagnose,geometry,WATER_DENSITY
from geo05_snow_density_volume import ICE_DENSITY
from alp_surface_energy import LF
from geo_obs_spatial_operator import canonical,sha

ART=17366710271
ZIP="bf53fd1540d6739a0cf6f224169ea7c0f613ea5a502b8f5542afabcf98ad113b"
PIN="63c231ed40f5e34ffaba0f73a32f0d53626ea4b1f7b3f65c4ec833bc4e997222"
RATE=1/1800
# Fixed, mechanistic hypotheses. Never fit these to LYSI or GPR.
CASES=(("MATRIX",False,None,1.),("ISOLATED",False,None,1.),
       ("LATERAL",True,None,1.),("FOCUS_1800",True,1800.,1.),
       ("FOCUS_300",True,300.,1.),("FOCUS_300_BARRIER",True,300.,.01))

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=29280 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        obj=json.loads(z.read("wfj-spring-conditional-shadow.json"))
    digest=obj.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(obj))!=PIN:raise ValueError("receipt identity")
    return obj

def stratigraphy(raw,height):
    root=ET.fromstring(raw);m=root.find(".//c:SnowProfileMeasurements",s.NS)
    out=[]
    for x in m.findall("c:stratProfile/c:Layer",s.NS):
        form=x.findtext("c:grainFormPrimary",namespaces=s.NS)
        if form not in ("IF","IFil","IFils","MFcr"):continue
        top=s.number(x,"c:depthTop","cm")/100;dz=s.number(x,"c:thickness","cm")/100
        if not 0<=top<top+dz<=height+1e-9:raise ValueError("barrier geometry")
        out.append({"form":form,"top_depth_m":top,"thickness_m":dz,
                    "ground_height_midpoint_m":height-top-dz/2,
                    "hardness":x.findtext("c:hardness",namespaces=s.NS)})
    if len(out)!=3:raise ValueError("frozen March30 stratigraphy")
    return out

def links(layers,barriers):
    # Fixed ground datum. Map a barrier only to a link between adjacent cell
    # centres. A barrier above the top centre is explicitly unresolved.
    top=math.fsum(x["depth_m"] for x in layers);centres=[]
    for x in layers:
        centres.append(top-x["depth_m"]/2);top-=x["depth_m"]
    match={}
    for i,(a,b) in enumerate(zip(centres,centres[1:])):
        q=[j for j,x in enumerate(barriers) if b<=x["ground_height_midpoint_m"]<a]
        if q:match[i]=q
    return match

def vertical(layers,dt,k,r0,factor,barriers):
    if factor==1.:
        return (*h.hydraulic(layers,dt,ksat=k,irreducible=r0,power=3. if r0>0 else 1.),0.)
    match=links(layers,barriers)
    old=[diagnose(x) for x in layers];new=[dict(x) for x in layers];flow=[0.]*len(layers);blocked=[]
    for i in reversed(range(len(layers))):
        x=layers[i];v=old[i];liq=v["liquid_kg_m2"];ice=v["ice_kg_m2"]
        pore=max(0.,x["depth_m"]-ice/ICE_DENSITY)*WATER_DENSITY
        residual=min(pore,r0*ice/(1-r0));mobile=max(0.,liq-residual)
        se=mobile/(pore-residual) if pore>residual else 0.
        wanted=min(mobile,WATER_DENSITY*k*max(0.,min(1.,se))**(3. if r0>0 else 1.)*dt)
        if i+1<len(layers):wanted=min(wanted,d.capacity(new[i+1]))
        q=wanted*factor if i in match else wanted
        if i in match:blocked.append(wanted-q)
        new[i]=d.change(new[i],-q)
        if i+1<len(layers):new[i+1]=d.change(new[i+1],q)
        flow[i]=q
    geometry(new)
    m,ee=totals(new);m0,e0=totals(layers)
    if abs(m-m0+flow[-1])>1e-8 or abs(ee-e0+LF*flow[-1])>1e-5:
        raise ArithmeticError("barrier vertical closure")
    return new,flow,flow[-1],math.fsum(blocked)

def router(lateral,tau,factor,barriers):
    def route(columns,pond,params,dt,inflow):
        f,_,km,kp,rm,rp,rate=params;areas=(1-f,f)
        if rate!=0 or inflow!=0 or any(v!=0 for v in pond):raise ValueError("zero-precipitation pilot only")
        before=d.total(columns,areas,pond)
        new=[[dict(x) for x in c] for c in columns]
        focus=freeze=0.
        if tau is not None:
            a,b=new[0][0],new[1][0];ai=diagnose(a);bi=diagnose(b)
            focus=min(areas[0]*ai["liquid_kg_m2"]*(-math.expm1(-dt/tau)),areas[1]*d.capacity(b))
            new[0][0]=d.change(a,-focus/areas[0]);new[1][0]=d.change(b,focus/areas[1])
            freeze=areas[1]*(diagnose(new[1][0])["ice_kg_m2"]-bi["ice_kg_m2"])
        out=[];blocked=0.
        for i,(k,res) in enumerate(((km,rm),(kp,rp))):
            new[i],_,q,v=vertical(new[i],dt,k,res,factor if i==0 else 1.,barriers)
            out.append(q*areas[i]);blocked+=v*areas[i]
        exchange=refreeze=0.
        if lateral:
            q=sp.lateral(new,areas,dt,RATE);new=q["columns"]
            exchange=q["net_matrix_to_preferential_mm"];refreeze=q["refrozen_increment_mm"]
        after=d.total(new,areas,pond);rr=math.fsum(out)
        if abs(after[0]-before[0]+rr)>1e-8 or abs(after[1]-before[1]+LF*rr)>1e-5:
            raise ArithmeticError("preferential entry closure")
        return new,list(pond),{"runoff":out,"lateral_net_mm":focus+exchange,
            "lateral_refrozen_mm":freeze+refreeze,
            "hydraulic_diagnostics":{"surface_focus_mm":focus,"overlap_exchange_net_mm":exchange,
                "focus_refreeze_mm":freeze,"overlap_refreeze_mm":refreeze,
                "barrier_blocked_flux_attempt_mm":blocked}}
    return route

def endpoint(columns,areas):
    out=[]
    for col,a in zip(columns,areas):
        z=math.fsum(x["depth_m"] for x in col);cold=[];liq=[]
        for x in col:
            dz=x["depth_m"];p=diagnose(x)
            overlap=max(0.,min(z,.5)-max(0.,z-dz))/dz
            cold.append(max(0.,-x["enthalpy_j_m2"])*overlap)
            liq.append(p["liquid_kg_m2"]);z-=dz
        out.append({"area_fraction":a,"lower_half_m_cold_content_j_m2_domain":math.fsum(cold),
                    "liquid_mm_domain":math.fsum(liq),"front_1pct":d.operator(col,.01)})
    return out

def run(previous,raw,files):
    p=next(x for x in previous["profiles"] if x["date"]=="20170330")
    initial=p["states"][0]["layers"];stamp=datetime.fromisoformat(p["states"][0]["fixed_utc_plus_one_label"])
    if sha(files[p["member"]])!=p["states"][0]["sha256"]:raise ValueError("profile identity")
    end=stamp+timedelta(days=1);_,_,rows=s.observations(raw);idx=dict(rows)
    left=max(t for t,_ in rows if t<=stamp);right=min(t for t,_ in rows if t>=end)
    seq=[(t,v) for t,v in rows if left<=t<=right]
    if len(seq)!=50 or any(v["PSUM"]!=0 for _,v in seq) or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):
        raise ValueError("March30 source bracket")
    shadow,_,audit=r.night_possible(seq)
    barriers=stratigraphy(files[p["member"]],p["states"][0]["height_m"])
    match=links(initial,barriers)
    result=[]
    for label,lateral,tau,factor in CASES:
        params=d.CASES["MATRIX_CONTROL" if label=="MATRIX" else "PREFERENTIAL_ISOLATED"]
        q=e.replay(shadow,stamp,initial,params,label,hydraulic_step=router(lateral,tau,factor,barriers),diagnostic_fn=endpoint)
        q["hypotheses"]={"overlap_exchange":lateral,"surface_capture_timescale_s":tau,
            "matrix_barrier_multiplier":factor,"preferential_bypasses_barrier":factor!=1.}
        result.append(q)
        print("WFJ March30 preferential",{k:v for k,v in q.items() if k not in ("points","last_columns","remesh_events")},flush=True)
    maps=[{v["utc"]:v for v in q["points"] if v["observed_tss_c"] is not None and v["radiance_equivalent_skin_c"] is not None} for q in result]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    scores={q["policy"]:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for q,m in zip(result,maps)}
    prior=next(x for x in p["runs"] if x["state"]==0 and x["mode"]=="GRAVITY" and x["dt_max"]==30.)
    scores["PERSISTENCE_PRIOR"]=s.metric([(seq[0][1]["TSS"]-273.15,maps[0][t]["observed_tss_c"]) for t in common])
    gpr=r.instrument_series(files,"data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt",1)
    gpr_context=[]
    for shift in (-60,0,60):
        pairs=[]
        for t,v in gpr.items():
            local=t-timedelta(minutes=shift)
            if not stamp<=local<=end or local not in idx:continue
            u=s.utc(local)
            pairs.append({"nominal_gpr_label":t.isoformat(),"utc_candidate":u,"raw_height_m":v[0]/100,
                "raw_lysi":idx[local]["LYSI"],"models":{q["policy"]:m[u]["matrix_front"] for q,m in zip(result,maps) if u in m}})
        gpr_context.append({"clock_shift_minutes":shift,"pairs":pairs})
    return {"schema":"geo-obs-wfj-spring-preferential-entry/0.1","prior_receipt":PIN,
        "source_sha256":sha(raw),"profile_sha256":p["states"][0]["sha256"],"initial_cold_content_j_m2":-totals(initial)[1],
        "barriers":barriers,"initial_mapped_links":{str(k):v for k,v in match.items()},
        "unresolved_barriers":[i for i in range(len(barriers)) if not any(i in v for v in match.values())],
        "runs":result,"common_tss_labels":common,"tss_scores":scores,"raw_positive_labels":p["raw_positive_labels"],
        "previous_gravity_runoff_mm":prior["runoff_mm"],"night_extra_audit":audit,
        "gpr_nominal_candidates":gpr_context,"clock_certified":False,"footprint_certified":False,
        "limitations":["Zero PSUM native bracket. Surface entry transfers existing liquid between domain areas, not external rain or imposed heat; 300/1800s timescales fixed hypotheses.",
            "Matrix barrier is a link multiplier at observed IF/MFcr location, not measured hydraulic conductivity or continuous lens; unresolved shallow barrier stays unresolved. Preferential bypass is hypothetical.",
            "Retains H11 thermal and explicit CFL gravity transport. No true Richards solver, no certified LYSI temporal edge or GPR reflectivity score, no selection of best scenario."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":LF*2,"conductivity_w_m_k":.2}
    y={**x,"enthalpy_j_m2":-10000.}
    a=[[x,y],[y,y]];b=[{"ground_height_midpoint_m":.2}]
    q,pond,diag=router(True,300.,.01,b)(a,[0.,0.],d.CASES["PREFERENTIAL_ISOLATED"],.1,0.)
    assert diag["hydraulic_diagnostics"]["surface_focus_mm"]>0
    assert a[0][0]==x and pond==[0.,0.]
    assert abs(d.total(q,(.9,.1),pond)[0]-d.total(a,(.9,.1),pond)[0]+sum(diag["runoff"]))<1e-8

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--previous")
    parser.add_argument("--archive");parser.add_argument("--instruments");parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out:parser.error("--out required")
    _,files=s.original(a.instruments);out=run(frozen(a.previous),s.source(a.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ March30 common",len(out["common_tss_labels"]),out["tss_scores"])
    print("WFJ March30 receipt",out["sha256_receipt"])
if __name__=="__main__":main()
