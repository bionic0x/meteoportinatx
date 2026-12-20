"""Local uncalibrated retention-memory and SSA aging sensitivity; no transport."""
import math
from alp_h11_layer_enthalpy import diagnose, WATER_DENSITY
from geo_obs_h11_stratified_ssa import properties
from geo_obs_h11_capillary import constitutive


def finite(x):
    return type(x) in (float,int) and math.isfinite(x)


def update(memory, layer, dt, *, alpha_wet, alpha_dry, n, theta_r,
           ssa_floor, tau_dry_s, tau_wet_s, lwc_scale):
    """Prescribed scanning envelope and first-order SSA sensitivity.

    Memory is carried across accepted steps on an unchanged layer identity.
    No validated transfer across remeshing, no fitted coefficients.
    """
    ssa, old_se, w = (memory[k] for k in ("ssa_m2_kg","previous_se","wetting_weight"))
    vals=(ssa,old_se,w,dt,alpha_wet,alpha_dry,n,theta_r,ssa_floor,tau_dry_s,tau_wet_s,lwc_scale)
    if not all(finite(v) for v in vals):
        raise ValueError("nonfinite parameters")
    if not (0<dt<=3600 and 0<ssa_floor<=ssa and 0<=old_se<=1 and 0<=w<=1
            and 0<alpha_dry<=alpha_wet and n>1 and 0<=theta_r<1
            and 0<tau_wet_s<=tau_dry_s and 0<lwc_scale<=1):
        raise ValueError("hypothesis domain")
    d=diagnose(layer)
    rho=d["ice_kg_m2"]/layer["depth_m"]
    lwc=d["liquid_kg_m2"]/(WATER_DENSITY*layer["depth_m"])
    initial=properties(rho,ssa,lwc,alpha=alpha_dry,n=n,theta_r=theta_r)
    se=initial["se"]
    if not 0<=se<=1:
        raise ValueError("saturation domain")
    if se>old_se:
        w=w+(1-w)*(se-old_se)/(1-old_se)
        branch="WETTING"
    elif se<old_se:
        w=w*se/old_se
        branch="DRYING"
    else:
        branch="UNCHANGED"
    f=min(1.,lwc/lwc_scale)
    rate=(1-f)/tau_dry_s+f/tau_wet_s
    next_ssa=ssa_floor+(ssa-ssa_floor)*math.exp(-dt*rate)
    q=properties(rho,next_ssa,lwc,alpha=alpha_dry,n=n,theta_r=theta_r)
    if se>0:
        hd,k=constitutive(se,alpha_dry,n,q["ksat_m_s"])
        hw,_=constitutive(se,alpha_wet,n,q["ksat_m_s"])
        head=(1-w)*hd+w*hw
        if not hd-1e-12<=head<=hw+1e-12:
            raise ArithmeticError("scanning envelope")
    else:
        hd=hw=head=None;k=0.
    return {"memory":{"ssa_m2_kg":next_ssa,"previous_se":se,"wetting_weight":w},
            "branch":branch,"se":se,"lwc_vol_fraction":lwc,
            "head_m":head,"main_heads_m":[hd,hw],"k_m_s":k,"ksat_m_s":q["ksat_m_s"],
            "ssa_rate_s_inverse":rate,"physical_validation":False,
            "operational":False,"ledger_eligible":False,"flux_applied":False}
