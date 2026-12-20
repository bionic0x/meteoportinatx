#!/usr/bin/env python3
"""Opt-in H11 unequal-geometry lateral transport; separate ice/soil constitutive pilots.
No claim of a fully coupled Richards or ice-lens model."""
import argparse
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_dual_spatial as sp
import geo_obs_wfj_dual_domain_march as d
import geo_obs_wfj_dual_domain_cfl as c
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_sno_initializer as s
from alp_h11_layer_enthalpy import diagnose, geometry, WATER_DENSITY
from geo05_snow_density_volume import ICE_DENSITY
from alp_surface_energy import LF,CI
from geo_obs_h11_capillary import constitutive
from geo_obs_h11_mass_exchange import totals
from geo_obs_spatial_operator import canonical,sha

EXCHANGE_RATE=1/1800
CW=4186.
HOMOGENIZE_RHO=700.

def coupled_step(columns,pond,params,dt,inflow):
    if params[-1]!=0:raise ValueError("use only isolated base transport")
    new,pending,q=d.step(columns,pond,params,dt,inflow)
    areas=(1-params[0],params[0])
    x=sp.lateral(new,areas,dt,EXCHANGE_RATE)
    return x["columns"],pending,{**q,"lateral_net_mm":x["net_matrix_to_preferential_mm"],
        "lateral_refrozen_mm":x["refrozen_increment_mm"]}

def receive(layer,tag,water):
    """Lens ice is an explicitly tagged SUBSET of the conserved bulk ice.
    No extra volume, mass or enthalpy; no hydraulic change before homogenization.
    This is not the full SNOWPACK independent IceR state."""
    before=diagnose(layer)
    if not 0<=tag<=before["ice_kg_m2"] or not 0<=water<=d.capacity(layer):
        raise ValueError("reservoir input")
    out=d.change(layer,water);after=diagnose(out)
    frozen=max(0.,after["ice_kg_m2"]-before["ice_kg_m2"])
    tag+=frozen
    if tag>after["ice_kg_m2"]+1e-9:raise ArithmeticError("tag subset")
    density=ICE_DENSITY*(after["ice_kg_m2"]/ICE_DENSITY+after["liquid_kg_m2"]/WATER_DENSITY)/out["depth_m"]
    transfer=tag if density>=HOMOGENIZE_RHO else 0.
    tag-=transfer
    return {"layer":out,"tagged_lens_ice_kg_m2":tag,"newly_refrozen_kg_m2":frozen,
        "homogenized_tag_kg_m2":transfer,"ice_equivalent_density":density,
        "mass_residual":out["mass_kg_m2"]-layer["mass_kg_m2"]-water,
        "energy_residual":out["enthalpy_j_m2"]-layer["enthalpy_j_m2"]-water*LF}

def entry_barrier(upper,lower,dt,*,alpha_upper=5.,alpha_lower=20.,ksat=1e-4):
    # Explicit suction-entry gate for a dry receiving layer, not a Richards solver.
    if not (0<dt<=300 and alpha_upper>0 and alpha_lower>0 and ksat>0):raise ValueError("barrier domain")
    se=d.saturation(upper);l=diagnose(lower);u=diagnose(upper)
    if l["liquid_kg_m2"]>1e-10:raise ValueError("only dry receiver benchmark")
    head,k=constitutive(se,alpha_upper,2.,ksat) if se>0 else (None,0.)
    threshold=-1/alpha_lower
    passed=head is not None and head>=threshold
    q=min(u["liquid_kg_m2"],d.capacity(lower),WATER_DENSITY*k*dt) if passed else 0.
    a=d.change(upper,-q);rec=receive(lower,0.,q);b=rec["layer"];geometry([a,b])
    m,h=totals([a,b]);m0,h0=totals([upper,lower])
    if abs(m-m0)>1e-8 or abs(h-h0)>1e-5:raise ArithmeticError("barrier closure")
    return {"upper_se":se,"upper_head_m":head,"entry_head_m":threshold,"entry_admitted":passed,
        "transfer_mm":q,"reservoir":rec,"mass_residual":m-m0,"energy_residual":h-h0}

def soil_model(raw):
    q=e.soil_spec(raw);v=q["source_raw"];z=v["Layer_Thick"]
    mw=z*(v["Vol_Frac_I"]*ICE_DENSITY+v["Vol_Frac_W"]*WATER_DENSITY)
    cs=z*v["Vol_Frac_S"]*v["Rho_S"]*v["HeatCapac_S"]
    pore=z*(1-v["Vol_Frac_S"])
    if not 0<mw<=pore*ICE_DENSITY or cs<=0:raise ValueError("soil pore capacity")
    return {"water_mass_kg_m2":mw,"mineral_capacity_j_m2_k":cs,"pore_m3_m2":pore,
        "source_raw":v,"origin":"January SNO material magnitudes, hypothetical unfrozen-water curve; no fitted soil properties"}

def soil_at(t,spec,width):
    # Monotone equilibrium sensitivity: retained liquid below zero from
    # exponential unfrozen-water curve, all liquid at/above zero.
    if not -50<=t<=20 or width<=0:raise ValueError("soil temperature")
    f=math.exp(t/width) if t<0 else 1.
    m=spec["water_mass_kg_m2"];ice=m*(1-f);liq=m*f
    cap=spec["mineral_capacity_j_m2_k"]+CI*ice+CW*liq
    energy=cap*t+LF*liq
    if ice/ICE_DENSITY+liq/WATER_DENSITY>spec["pore_m3_m2"]+1e-12:raise ArithmeticError("soil volume")
    return {"temperature_c":t,"ice_kg_m2":ice,"liquid_kg_m2":liq,"enthalpy_j_m2":energy}

def invert_soil(energy,spec,width):
    lo,hi=-50.,20.
    if not soil_at(lo,spec,width)["enthalpy_j_m2"]<=energy<=soil_at(hi,spec,width)["enthalpy_j_m2"]:
        raise ValueError("soil enthalpy domain")
    for _ in range(64):
        mid=(lo+hi)/2
        if soil_at(mid,spec,width)["enthalpy_j_m2"]<energy:lo=mid
        else:hi=mid
    q=soil_at((lo+hi)/2,spec,width)
    if abs(q["enthalpy_j_m2"]-energy)>1e-6:raise ArithmeticError("soil inversion")
    return q

def pilots(spec):
    lo={"depth_m":.1,"mass_kg_m2":30.,"enthalpy_j_m2":-30*CI*5,"conductivity_w_m_k":.2}
    ice=20.;pore=.1-ice/ICE_DENSITY
    barriers=[]
    for se in (.2,.8,.99):
        water=se*pore*WATER_DENSITY
        x={"depth_m":.1,"mass_kg_m2":ice+water,"enthalpy_j_m2":LF*water,"conductivity_w_m_k":.2}
        barriers.append(entry_barrier(x,lo,30.))
    if barriers[0]["entry_admitted"] or not barriers[-1]["entry_admitted"] or barriers[-1]["transfer_mm"]<=0:
        raise ArithmeticError("barrier contrast")
    near={"depth_m":.1,"mass_kg_m2":69.9,"enthalpy_j_m2":-69.9*CI*5,"conductivity_w_m_k":.4}
    tag=receive(near,.02,.2)
    if tag["homogenized_tag_kg_m2"]<=0 or tag["tagged_lens_ice_kg_m2"]!=0:raise ArithmeticError("homogenization control")
    soil=[]
    for width in (.1,.5,1.):
        old=soil_at(-.5,spec,width);history=[old];energy=old["enthalpy_j_m2"]
        # Use fixed prescribed heat pulse to fully thaw, then return to initial enthalpy.
        pulse=soil_at(.5,spec,width)["enthalpy_j_m2"]-energy
        for heat in (pulse/2,pulse/2,-pulse/2,-pulse/2):
            energy+=heat;q=invert_soil(energy,spec,width)
            if abs(q["ice_kg_m2"]+q["liquid_kg_m2"]-spec["water_mass_kg_m2"])>1e-10:raise ArithmeticError("soil mass")
            history.append({**q,"external_heat_j_m2":heat,"energy_residual":q["enthalpy_j_m2"]-energy})
        if abs(history[-1]["temperature_c"]-old["temperature_c"])>1e-9:raise ArithmeticError("soil cycle")
        soil.append({"width_c":width,"pulse_j_m2":pulse,"history":history})
    return {"capillary_entry":barriers,"ice_tag_homogenization":tag,"soil_freeze_thaw":soil}

def run(profile,raw,files):
    p=next(x for x in profile["profiles"] if x["member"]==profile["selected"])
    start=datetime.fromisoformat(p["profile_label"]).astimezone(s.LOCAL).replace(tzinfo=None)
    end=start+timedelta(days=1);_,_,rows=s.observations(raw)
    seq=[(t,v) for t,v in rows if start-timedelta(minutes=15)<=t<=end+timedelta(minutes=15)]
    if len(seq)!=50 or any(v["PSUM"]!=0 for _,v in seq):raise ValueError("forcing support")
    shadow,_,_=r.night_possible(seq)
    q=e.replay(shadow,start,p["layers"],d.CASES["PREFERENTIAL_ISOLATED"],"PPL_LATERAL",hydraulic_step=coupled_step)
    spec=soil_model(files);return {"schema":"geo-obs-wfj-lateral-ice-soil/0.1","source_sha256":sha(raw),
        "coupled_replay":q,"soil_spec":spec,"pilots":pilots(spec),
        "limitations":["Opt-in geometry overlap after vertical gravity transport; atomic macrostep ledger. No capillary pressure or energy transfer except 0C liquid enthalpy.",
            "Ice lens tag is a subset of existing solid ice; classification only, not a distinct hydraulic volume or prognostic lens geometry. 700kg/m3 threshold literature-inspired, no calibrated microstructure.",
            "Capillary-entry pilot uses prescribed VG head vs coarse entry suction on a dry receiver, no Richards solution.",
            "Soil exponential freezing-curve sensitivity is an independent enthalpy pulse benchmark, not coupled to March replay or a calibrated soil water-retention model."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-50*CI*2,"conductivity_w_m_k":.2}
    q=receive(x,0.,.1)
    assert q["tagged_lens_ice_kg_m2"]>0 and abs(q["mass_residual"])<1e-8
    assert abs(q["energy_residual"])<1e-5
    spec={"water_mass_kg_m2":1.,"mineral_capacity_j_m2_k":10000.,"pore_m3_m2":.004}
    assert abs(invert_soil(soil_at(-.5,spec,.5)["enthalpy_j_m2"],spec,.5)["temperature_c"]+.5)<1e-9
    q=pilots(spec)
    assert len(q["soil_freeze_thaw"])==3

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--profile");p.add_argument("--archive")
    p.add_argument("--instruments");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    _,files=s.original(a.instruments)
    out=run(c.frozen(a.profile),s.source(a.archive),files);out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ lateral", {k:v for k,v in out["coupled_replay"].items() if k not in ("points","last_columns","remesh_events")})
    print("WFJ ice soil",out["pilots"])
    print("WFJ lateral ice soil receipt",out["sha256_receipt"])
if __name__=="__main__":main()
