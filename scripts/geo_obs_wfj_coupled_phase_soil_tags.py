#!/usr/bin/env python3
"""Opt-in coupled phase-change soil and conservative persistent ice classification.
Tags are subsets of bulk solid ice; do not alter permeability or snow geometry."""
import argparse
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_lateral_ice_soil as p
import geo_obs_wfj_dual_spatial as sp
import geo_obs_wfj_dual_domain_march as d
import geo_obs_wfj_dual_domain_cfl as c
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_geometry_ground as g
from alp_h11_layer_enthalpy import diagnose, geometry, WATER_DENSITY
from alp_surface_energy import CI, LF
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_spatial_operator import canonical,sha

TAG="lens_tag_kg_m2"
CREATED="lens_created_kg_m2"
MELTED="lens_removed_phase_kg_m2"
HOMOG="lens_homogenized_kg_m2"
FIELDS=(TAG,CREATED,MELTED,HOMOG)

class PhaseSoil:
    def __init__(self,files,width):
        self.spec=p.soil_model(files);self.width=width
        self.resistance=e.soil_spec(files)["half_resistance_m2_k_w"]
    def initial(self,t):
        return p.soil_at(t,self.spec,self.width)["enthalpy_j_m2"]
    def describe(self,energy):
        return p.invert_soil(energy,self.spec,self.width)
    def temperature(self,energy):
        return self.describe(energy)["temperature_c"]
    def advance(self,energy,heat):
        q=energy+heat;self.describe(q)
        return q
    def flux(self,layers,energy):
        basal=layers[-1];t=diagnose(basal)["temperature_c"]
        conductance=1/(self.resistance+basal["depth_m"]/(2*basal["conductivity_w_m_k"]))
        # Mineral capacity is a conservative positive lower bound on dH/dT
        # of this particular monotone freezing curve over the declared domain.
        return conductance*(self.temperature(energy)-t),.5/(conductance*(1/(basal["mass_kg_m2"]*CI)+1/self.spec["mineral_capacity_j_m2_k"]))

def update_tag(before,after,*,lateral=False):
    a=diagnose(before);b=diagnose(after);q=dict(after)
    for k in FIELDS:q[k]=before.get(k,0.)
    old=q[TAG]
    if not 0<=old<=a["ice_kg_m2"]+1e-10:raise ValueError("tag subset")
    # Phase loss or sublimation removes tagged ice in proportion to old ice.
    if b["ice_kg_m2"]<a["ice_kg_m2"]:
        q[TAG]=old*b["ice_kg_m2"]/a["ice_kg_m2"]
        q[MELTED]+=old-q[TAG]
    if lateral and b["ice_kg_m2"]>a["ice_kg_m2"]:
        created=b["ice_kg_m2"]-a["ice_kg_m2"]
        q[TAG]+=created;q[CREATED]+=created
    density=ICE_DENSITY*(b["ice_kg_m2"]/ICE_DENSITY+b["liquid_kg_m2"]/WATER_DENSITY)/q["depth_m"]
    if density>=p.HOMOGENIZE_RHO:
        q[HOMOG]+=q[TAG];q[TAG]=0.
    if q[TAG]>b["ice_kg_m2"]+1e-9 or abs(q[CREATED]-q[MELTED]-q[HOMOG]-q[TAG])>1e-9:
        raise ArithmeticError("persistent tag closure")
    return q

def thermal_transform(before,after):
    if len(before)!=len(after):raise ValueError("thermal tag geometry")
    return [update_tag(a,b) for a,b in zip(before,after)]

def remesh(layers):
    out=list(layers);events=[]
    while len(out)>1 and out[0]["depth_m"]<g.MIN_DEPTH:
        a,b=out[:2]
        # Reuse exact extensive remesh on only the first two cells.
        new,ev=g.merge_top([a,b])
        if len(new)!=1:raise ArithmeticError("remesh tag")
        q=new[0];old_ice=diagnose(a)["ice_kg_m2"]+diagnose(b)["ice_kg_m2"]
        new_ice=diagnose(q)["ice_kg_m2"]
        for k in FIELDS:q[k]=a.get(k,0.)+b.get(k,0.)
        original=q[TAG]
        if new_ice<old_ice:
            q[TAG]*=new_ice/old_ice;q[MELTED]+=original-q[TAG]
        q=update_tag(q,q)
        events.extend(ev);out=[q,*out[2:]]
    return out,events

def coupled_step(columns,pond,params,dt,inflow):
    new,pending,q=d.step(columns,pond,params,dt,inflow)
    new=[thermal_transform(a,b) for a,b in zip(columns,new)]
    areas=(1-params[0],params[0])
    x=sp.lateral(new,areas,dt,p.EXCHANGE_RATE)
    after=[[update_tag(a,b,lateral=True) for a,b in zip(old,current)] for old,current in zip(new,x["columns"])]
    return after,pending,{**q,"lateral_net_mm":x["net_matrix_to_preferential_mm"],
        "lateral_refrozen_mm":x["refrozen_increment_mm"]}

def tag_summary(columns,areas):
    out={k:math.fsum(a*math.fsum(x.get(k,0.) for x in col) for a,col in zip(areas,columns)) for k in FIELDS}
    out["residual"]=out[CREATED]-out[MELTED]-out[HOMOG]-out[TAG]
    if abs(out["residual"])>1e-9:raise ArithmeticError("area-weighted tag ledger")
    return out

def run(profile,raw,files):
    p0=next(x for x in profile["profiles"] if x["member"]==profile["selected"])
    start=datetime.fromisoformat(p0["profile_label"]).astimezone(s.LOCAL).replace(tzinfo=None)
    end=start+timedelta(days=1);_,_,rows=s.observations(raw)
    seq=[(t,v) for t,v in rows if start-timedelta(minutes=15)<=t<=end+timedelta(minutes=15)]
    if len(seq)!=50 or any(v["PSUM"]!=0 for _,v in seq):raise ValueError("forcing support")
    shadow,_,_=r.night_possible(seq);runs=[];params=d.CASES["PREFERENTIAL_ISOLATED"]
    spec=e.soil_spec(files)
    # Same initial geometry and forcing, independent sensible control and
    # phase-curve sensitivities. Ice tag changes bookkeeping only.
    for width in (None,.1,.5,1.):
        phase=None if width is None else PhaseSoil(files,width)
        q=e.replay(shadow,start,p0["layers"],params,"SENSIBLE_TAGGED" if width is None else "PHASE_TAGGED_"+str(width),
                   spec,hydraulic_step=coupled_step,soil_phase=phase,remesh_fn=remesh,thermal_transform=thermal_transform)
        q["width_c"]=width;q["tag_summary"]=tag_summary(q["last_columns"],(1-params[0],params[0]))
        if abs(q["tag_summary"][CREATED]-q["lateral_refrozen_mm"])>1e-8:
            raise ArithmeticError("lateral tag creation identity")
        runs.append(q)
        print("WFJ phase soil tag",{k:v for k,v in q.items() if k not in ("points","last_columns","remesh_events")},flush=True)
    maps=[{v["utc"]:v for v in x["points"] if v["observed_tss_c"] is not None and v["radiance_equivalent_skin_c"] is not None} for x in runs]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    scores={x["policy"]:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for x,m in zip(runs,maps)}
    return {"schema":"geo-obs-wfj-coupled-phase-soil-tags/0.1","source_sha256":sha(raw),"runs":runs,"common_labels":common,"scores":scores,
        "limitations":["Phase soil enthalpy now exchanges equal/opposite ground flux with each snow column. Fixed water mass, mineral capacity and hypothetical freezing curve; no coupled water flux into soil.",
            "Tagged lateral refrozen ice is a prognostic classification subset; proportional loss during melt/sublimation, conservative top remesh, classification homogenization at 700kg/m3. Does not alter permeability, volume or total enthalpy.",
            "Same March zero-PSUM case and radiation shadow. No independent ice lens geometry, no calibrated soil curve, no certified runoff/GPR skill or production promotion."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-50*CI*2,"conductivity_w_m_k":.2}
    y=d.change(x,.1);a=update_tag(x,y,lateral=True)
    assert a[TAG]>.099 and a[CREATED]>.099
    q=update_tag(a,{**a,"enthalpy_j_m2":LF*2})
    assert 0<q[TAG]<a[TAG] and abs(q[CREATED]-q[MELTED]-q[HOMOG]-q[TAG])<1e-10
    assert abs(tag_summary([[q],[q]],(.9,.1))["residual"])<1e-10

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--profile");parser.add_argument("--archive")
    parser.add_argument("--instruments");parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out:parser.error("--out required")
    _,files=s.original(a.instruments);out=run(c.frozen(a.profile),s.source(a.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ phase soil tag receipt",out["sha256_receipt"])
if __name__=="__main__":main()
