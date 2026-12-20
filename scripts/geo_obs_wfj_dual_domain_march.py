#!/usr/bin/env python3
"""Conservative parallel matrix/preferential transport pilot, not a Richards solver.
Layer state is per unit domain area; every exchange is in total horizontal-area units.
No change to the operational H11 solver or its defaults."""
import argparse
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET
from alp_h11_layer_enthalpy import diagnose, geometry, WATER_DENSITY
from alp_surface_energy import CI, LF
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_h11_hydraulic_skin import hydraulic
from geo_obs_h11_mass_exchange import totals
from geo_obs_wfj_sno_initializer import original, number, NS, conductivity
from geo_obs_spatial_operator import canonical, sha

PROFILE="data/TraditionalProfiles/20170314/5wj-20170314_niViz6_83575.caaml"
DT=(60,30,15)
# All are sensitivity hypotheses, not fitted to observed drainage or GPR.
CASES={
    "MATRIX_CONTROL":(.1,.1,1e-4,1e-4,.05,.05,0.),
    "PREFERENTIAL_ISOLATED":(.1,.8,1e-4,5e-3,.05,0.,0.),
    "PREFERENTIAL_EXCHANGE":(.1,.8,1e-4,5e-3,.05,0.,1/1800),
}

def profile(raw):
    root=ET.fromstring(raw);m=root.find(".//c:SnowProfileMeasurements",NS)
    t=root.find(".//c:recordTime/c:TimeInstant/c:timePosition",NS)
    if m is None or m.get("dir")!="top down" or t is None:raise ValueError("profile metadata")
    height=number(m,"c:profileDepth","cm")/100
    swe=number(m,"c:snowPackCond/c:hS/c:Components/c:waterEquivalent","kgm-2")
    d=[(number(x,"c:depthTop","cm")/100,number(x,"c:thickness","cm")/100,number(x,"c:density","kgm-3")) for x in m.findall("c:densityProfile/c:Layer",NS)]
    tp=[(number(x,"c:depth","cm")/100,number(x,"c:snowTemp","degC")) for x in m.findall("c:tempProfile/c:Obs",NS)]
    wet=sorted({x.text for x in m.findall(".//c:wetness",NS)})
    out={"profile_label":t.text,"height_m":height,"declared_swe_mm":swe,"density_observations":d,"temperature_observations":tp,
         "wetness_codes":wet,"sha256":sha(raw),"density_integral_mm":math.fsum(z*r for _,z,r in d),"lwc_measured":None}
    if not d or not tp: return {**out,"status":"UNKNOWN_PROFILE_SUPPORT"},None
    cursor=0.
    for a,z,r in d:
        if abs(a-cursor)>1e-8 or not z>0 or not 0<r<ICE_DENSITY:return {**out,"status":"UNKNOWN_DENSITY_SUPPORT"},None
        cursor=a+z
    out["density_covered_m"]=cursor
    out["temperature_range_m"]=[tp[0][0],tp[-1][0]]
    if abs(cursor-height)>1e-8 or abs(tp[0][0])>1e-8 or abs(tp[-1][0]-height)>1e-8:
        return {**out,"status":"UNKNOWN_FULL_DEPTH_SUPPORT"},None
    if any(b[0]<=a[0] for a,b in zip(tp,tp[1:])) or any(not -50<=v<=0 for _,v in tp):
        return {**out,"status":"UNKNOWN_TEMPERATURE_DOMAIN"},None
    # Union of actual density boundaries and temperature knots. Integrate linear T
    # exactly in each constant-density cell; no extrapolation or mass rescaling.
    edges=sorted({round(x,10) for x in [0.,height,*[a for a,_,_ in d],*[a+z for a,z,_ in d],*[a for a,_ in tp]]})
    layers=[]
    for a,b in zip(edges,edges[1:]):
        mid=(a+b)/2
        rho=next(r for z,l,r in d if z-1e-9<=mid<=z+l+1e-9)
        z0,t0,z1,t1=next((x,u,y,v) for (x,u),(y,v) in zip(tp,tp[1:]) if x-1e-9<=mid<=y+1e-9)
        temp=t0+(t1-t0)*(mid-z0)/(z1-z0)
        mass=rho*(b-a)
        layers.append({"depth_m":b-a,"mass_kg_m2":mass,"enthalpy_j_m2":mass*CI*temp,
                       "conductivity_w_m_k":conductivity(rho)})
    geometry(layers)
    if abs(totals(layers)[0]-out["density_integral_mm"])>1e-8:raise ArithmeticError("profile mass")
    return {**out,"status":"CONDITIONAL_DRY_INITIALIZER","cells":len(layers),"layers":layers,
        "lwc_hypothesis":0.,"temperature_operator":"piecewise linear exact cell integral"},layers

def capacity(x):
    # Conservative ice-volume limit even if all newly added water freezes.
    return diagnose(x)["air_volume_m3_m2"]*ICE_DENSITY

def change(x,mass):
    q={**x,"mass_kg_m2":x["mass_kg_m2"]+mass,"enthalpy_j_m2":x["enthalpy_j_m2"]+LF*mass}
    diagnose(q)
    return q

def total(columns,areas,pond):
    m=math.fsum(a*totals(c)[0] for a,c in zip(areas,columns))+math.fsum(pond)
    e=math.fsum(a*totals(c)[1] for a,c in zip(areas,columns))+LF*math.fsum(pond)
    return m,e

def saturation(x):
    d=diagnose(x);p=x["depth_m"]-d["ice_kg_m2"]/ICE_DENSITY
    return d["liquid_kg_m2"]/(WATER_DENSITY*p) if p>0 else 0.

def operator(layers,threshold):
    """Contiguous wet matrix depth; no inference from preferential fingers.
    Return None for absence of a resolved surface-connected wet cell."""
    depth=0.;last=0.;connected=True;wet_cells=0
    for x in layers:
        depth+=x["depth_m"]
        wet=diagnose(x)["liquid_kg_m2"]/(WATER_DENSITY*x["depth_m"])>=threshold
        if wet:wet_cells+=1
        if connected and wet:last=depth
        else:connected=False
    return {"threshold_vol":threshold,"surface_connected_depth_m":last if last else None,
            "height_above_ground_m":depth-last if last else None,"wet_cells":wet_cells,
            "operator_scope":"conditional matrix threshold; not calibrated radar reflectivity"}

def step(columns,pond,params,dt,inflow):
    f,frac,km,kp,rm,rp,rate=params
    if not (0<f<1 and 0<=frac<=1 and 0<dt<=300 and inflow>=0 and rate>=0):raise ValueError("domain")
    areas=(1-f,f);before=total(columns,areas,pond)
    oldice=[[diagnose(x)["ice_kg_m2"] for x in c] for c in columns]
    routed=[];out=[];flows=[]
    for c,k,r,a in zip(columns,(km,kp),(rm,rp),areas):
        q,flow,b=hydraulic(c,dt,ksat=k,irreducible=r,power=3. if r>0 else 1.)
        routed.append(q);out.append(a*b);flows.append([a*x for x in flow])
    # Old-state vertical transport precedes new input: no instantaneous cascade.
    exchange=[]
    for i,(a,b) in enumerate(zip(*routed)):
        sa,sb=saturation(a),saturation(b)
        donor=0 if sa>sb else 1;receiver=1-donor
        src=routed[donor][i];dst=routed[receiver][i]
        mobile=diagnose(src)["liquid_kg_m2"]*areas[donor]
        requested=mobile*(-math.expm1(-rate*dt))*abs(sa-sb)
        q=min(requested,capacity(dst)*areas[receiver])
        routed[donor][i]=change(src,-q/areas[donor]);routed[receiver][i]=change(dst,q/areas[receiver])
        exchange.append(q if donor==0 else -q)
    newpond=[pond[0]+(1-frac)*inflow,pond[1]+frac*inflow]
    accepted=[]
    for i,(a,c) in enumerate(zip(areas,routed)):
        q=min(newpond[i],capacity(c[0])*a)
        c[0]=change(c[0],q/a);newpond[i]-=q;accepted.append(q)
        geometry(c)
    freeze=[[a*(diagnose(x)["ice_kg_m2"]-oldice[j][i]) for i,x in enumerate(c)] for j,(a,c) in enumerate(zip(areas,routed))]
    # Water-only transport at 0 C, no external heat: ice can increase by refreeze,
    # never decrease. Track incremental solid mass, not a second mass reservoir.
    if min(v for row in freeze for v in row)<-1e-9:raise ArithmeticError("unexpected melt")
    after=total(routed,areas,newpond);runoff=math.fsum(out)
    mr=after[0]-before[0]-inflow+runoff
    er=after[1]-before[1]-LF*(inflow-runoff)
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("dual domain conservation")
    return routed,newpond,{"runoff":out,"vertical_fluxes":flows,"matrix_to_preferential":exchange,
            "accepted":accepted,"refrozen":freeze,"mass_residual":mr,"energy_residual":er}

def simulate(initial,params,dt,amount,seconds=21600,prewarm=False):
    # For mechanistic control only, set preferential domain to 0 C when requested.
    # This changes initial energy explicitly; no unaccounted heat.
    columns=[[dict(x) for x in initial] for _ in range(2)]
    if prewarm:columns[1]=[{**x,"enthalpy_j_m2":0.} for x in columns[1]]
    areas=(1-params[0],params[0]);pond=[0.,0.];m0,e0=total(columns,areas,pond)
    out=[[],[]];fr=[[0.]*len(initial) for _ in range(2)];ext=[];cross=[];history=[];maxmr=maxer=0.;first=[None,None]
    for sec in range(0,seconds,dt):
        inflow=amount*dt/10800 if sec<10800 else 0.
        columns,pond,q=step(columns,pond,params,dt,inflow);ext.append(inflow)
        for i in range(2):
            out[i].append(q["runoff"][i])
            if q["runoff"][i]>1e-9 and first[i] is None:first[i]=sec+dt
            fr[i]=[x+y for x,y in zip(fr[i],q["refrozen"][i])]
        cross.extend(q["matrix_to_preferential"])
        maxmr=max(maxmr,abs(q["mass_residual"]));maxer=max(maxer,abs(q["energy_residual"]))
        if (sec+dt)%1800==0:
            history.append({"seconds":sec+dt,"matrix_front":[operator(columns[0],v) for v in (.01,.02,.03)],
                "preferential_front_separate":operator(columns[1],.02),
                "runoff_mm_by_domain":[math.fsum(v) for v in out],"surface_pending_mm":list(pond)})
    m,e=total(columns,areas,pond);runoff=[math.fsum(v) for v in out]
    mr=m-m0-math.fsum(ext)+math.fsum(runoff);er=e-e0-LF*(math.fsum(ext)-math.fsum(runoff))
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("trajectory conservation")
    return {"dt":dt,"pulse_mm":amount,"prewarm_preferential":prewarm,"initial_mass_mm":m0,"initial_energy_j_m2":e0,
        "runoff_mm_by_domain":runoff,"first_runoff_seconds":first,"surface_pending_mm":pond,
        "refrozen_mm_by_domain":[math.fsum(v) for v in fr],"refrozen_by_layer_mm":fr,"net_lateral_matrix_to_preferential_mm":math.fsum(cross),
        "mass_residual":mr,"energy_residual":er,"max_step_mass_residual":maxmr,"max_step_energy_residual":maxer,
        "history":history,"final_columns":columns}

def run(files):
    inventory=[];selected=None
    for name in sorted(files):
        if "TraditionalProfiles/201703" in name and name.endswith(".caaml"):
            p,l=profile(files[name]);inventory.append({"member":name,**p})
            if name==PROFILE:selected=l
    if len(inventory)!=5 or selected is None or sum(x["status"]=="CONDITIONAL_DRY_INITIALIZER" for x in inventory)!=1:
        raise ValueError("frozen March support")
    rows=[]
    # Same profile, fixed external synthetic pulses, no actual forecast skill.
    for name,params in CASES.items():
        for amount in (12.,36.):
            for dt in DT:
                rows.append({"case":name,"parameters":params,**simulate(selected,params,dt,amount)})
    # Mechanistic positive control: independently stated isothermal preferential domain.
    for dt in DT:
        rows.append({"case":"WARM_PREFERENTIAL_POSITIVE_CONTROL","parameters":CASES["PREFERENTIAL_ISOLATED"],
                     **simulate(selected,CASES["PREFERENTIAL_ISOLATED"],dt,36.,prewarm=True)})
    if not all(x["runoff_mm_by_domain"][1]>0 for x in rows if x["case"]=="WARM_PREFERENTIAL_POSITIVE_CONTROL"):
        raise ArithmeticError("positive control")
    return {"schema":"geo-obs-wfj-dual-domain-march/0.1","profiles":inventory,"selected":PROFILE,"runs":rows,
        "limitations":["Parallel independent-area finite-rate gravity columns plus conservative lateral liquid exchange, not Richards equations.",
           "Prescribed liquid pulses, no atmosphere or heat diffusion, no measured SSA/LWC or preferential fraction. Cold profile uses conditional dry state.",
           "Refrozen ice is incremental solid mass already in enthalpy state, not a distinct lens or duplicate mass reservoir.",
           "Surface pond is retained explicitly outside snow and does not become runoff. Matrix front is a threshold operator not calibrated GPR response.",
           "No time alignment, independent forecast score, hydraulic validation or promotion."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":0.,"conductivity_w_m_k":.2}
    q=simulate([x,x],CASES["MATRIX_CONTROL"],30,12.)
    assert abs(q["runoff_mm_by_domain"][0]/.9-q["runoff_mm_by_domain"][1]/.1)<1e-8
    assert operator([x],.02)["height_above_ground_m"] is None
    cols=[[x,x],[x,x]]
    _,pond,q=step(cols,[0.,0.],CASES["PREFERENTIAL_ISOLATED"],30,1000.)
    assert sum(pond)>0 and sum(q["runoff"])==0 and abs(q["mass_residual"])<1e-8

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--instruments")
    p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    _,files=original(a.instruments);d=run(files);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("WFJ March profile audit",[{k:v for k,v in x.items() if k not in ("layers","temperature_observations","density_observations")} for x in d["profiles"]])
    for q in d["runs"]:print("WFJ dual", {k:v for k,v in q.items() if k not in ("history","final_columns","refrozen_by_layer_mm")})
    print("WFJ dual receipt",d["sha256_receipt"])
if __name__=="__main__":main()
