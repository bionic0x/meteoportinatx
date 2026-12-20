#!/usr/bin/env python3
"""Explicit SSA/LWC stratified gravity-flow hypothesis, independent of production H11."""
import math
from alp_h11_layer_enthalpy import diagnose, geometry, WATER_DENSITY
from alp_surface_energy import LF
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_h11_capillary import constitutive
from geo_obs_h11_mass_exchange import totals


def properties(dry_density, ssa, lwc, *, alpha=10., n=2., theta_r=.02):
    """SSA m²/kg ice, dry density kg/m³, LWC m³/m³; no negative clipping.
    Calonne et al. (2012) permeability, fixed 0 C water viscosity.
    VG shape parameters are explicit hypotheses, not inferred from optical radius.
    """
    if not all(math.isfinite(x) for x in (dry_density,ssa,lwc,alpha,n,theta_r)):
        raise ValueError("nonfinite layer")
    if not (0<dry_density<ICE_DENSITY and ssa>0 and alpha>0 and n>1 and 0<=theta_r<1):
        raise ValueError("layer domain")
    porosity=1-dry_density/ICE_DENSITY
    if not 0<=lwc<=porosity or theta_r>=porosity:
        raise ValueError("LWC/porosity domain")
    radius=3/(ICE_DENSITY*ssa)
    intrinsic=3*radius**2*math.exp(-.013*dry_density)
    ksat=intrinsic*WATER_DENSITY*9.81/.001792
    se=max(0.,(lwc-theta_r)/(porosity-theta_r))
    head,k=constitutive(se,alpha,n,ksat) if se>0 else (None,0.)
    return {"dry_density_kg_m3":dry_density,"ssa_m2_kg":ssa,"lwc_vol_fraction":lwc,
            "porosity":porosity,"equivalent_radius_m":radius,"intrinsic_permeability_m2":intrinsic,
            "ksat_m_s":ksat,"se":se,"head_m":head,"k_m_s":k}


def route(layers, ssa, dt, *, theta_r=.02, alpha=10., n=2., cos_slope=1.):
    """Finite gravity-only flux from old per-layer state; no pressure-gradient or Richards claim."""
    if len(layers)!=len(ssa) or not layers or not 0<dt<=300 or not 0<cos_slope<=1:
        raise ValueError("route domain")
    old=[diagnose(x) for x in layers]
    new=[dict(x) for x in layers]
    props=[properties(d["ice_kg_m2"]/x["depth_m"],s,
            d["liquid_kg_m2"]/(WATER_DENSITY*x["depth_m"]),alpha=alpha,n=n,theta_r=theta_r)
           for x,d,s in zip(layers,old,ssa)]
    flow=[0.]*len(layers)
    for i in reversed(range(len(layers))):
        x=layers[i]
        mobile=max(0.,old[i]["liquid_kg_m2"]-theta_r*x["depth_m"]*WATER_DENSITY)
        q=min(mobile,WATER_DENSITY*props[i]["k_m_s"]*cos_slope*dt)
        if i+1<len(layers):
            q=min(q,diagnose(new[i+1])["air_volume_m3_m2"]*ICE_DENSITY)
            new[i+1]["mass_kg_m2"]+=q
            new[i+1]["enthalpy_j_m2"]+=LF*q
        new[i]["mass_kg_m2"]-=q
        new[i]["enthalpy_j_m2"]-=LF*q
        flow[i]=q
    geometry(new)
    for i,(before,after) in enumerate(zip(layers,new)):
        net=(flow[i-1] if i else 0.)-flow[i]
        if abs(after["mass_kg_m2"]-before["mass_kg_m2"]-net)>1e-8 or abs(after["enthalpy_j_m2"]-before["enthalpy_j_m2"]-LF*net)>1e-5:
            raise ArithmeticError("layer closure")
    m,e=totals(new)
    m0,e0=totals(layers)
    mr=m-m0+flow[-1]
    er=e-e0+LF*flow[-1]
    if abs(mr)>1e-8 or abs(er)>1e-5:
        raise ArithmeticError("column closure")
    return {"layers":new,"properties":props,"flows_kg_m2":flow,"runoff_kg_m2":flow[-1],
            "mass_residual":mr,"energy_residual":er,"physical_validation":False,
            "operational":False,"ledger_eligible":False}


def self_test():
    assert properties(300,10,.1)["ksat_m_s"]>properties(300,50,.1)["ksat_m_s"]
    assert properties(300,30,0)["k_m_s"]==0
    try:
        properties(300,30,-.01)
    except ValueError:
        pass
    else:
        raise AssertionError("negative LWC must be rejected")
    layers=[{"mass_kg_m2":40.,"depth_m":.15,"conductivity_w_m_k":.2,"enthalpy_j_m2":10*LF},
            {"mass_kg_m2":80.,"depth_m":.3,"conductivity_w_m_k":.3,"enthalpy_j_m2":20*LF}]
    a=route(layers,[10.,50.],60)
    b=route(layers,[50.,10.],60)
    assert a["runoff_kg_m2"]>0 and b["runoff_kg_m2"]>a["runoff_kg_m2"]
    assert a["properties"][0]["ssa_m2_kg"]==10
    assert abs(a["mass_residual"])<1e-8 and abs(b["energy_residual"])<1e-5
    print("SSA/LWC synthetic per-stratum route PASS",a["flows_kg_m2"],b["flows_kg_m2"])


if __name__=="__main__":
    self_test()
