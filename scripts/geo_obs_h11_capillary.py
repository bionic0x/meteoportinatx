#!/usr/bin/env python3
"""Van Genuchten–Mualem constitutive sensitivities and conservative bidirectional interface pilot."""
import argparse,json,math
from pathlib import Path
from alp_h11_layer_enthalpy import diagnose,geometry,WATER_DENSITY
from geo05_snow_density_volume import ICE_DENSITY
from alp_surface_energy import LF
from geo_obs_h11_mass_exchange import totals
from geo_obs_spatial_operator import canonical,sha

def constitutive(se,alpha,n,ksat):
    if not all(math.isfinite(x) for x in (se,alpha,n,ksat)) or not(0<se<=1 and alpha>0 and n>1 and ksat>=0):raise ValueError("VG domain")
    m=1-1/n
    head=-((se**(-1/m)-1)**(1/n))/alpha
    k=ksat*math.sqrt(se)*(1-(1-se**(1/m))**m)**2
    return head,k

def interface(a,b,dt,*,alpha=(10.,10.),n=(2.,2.),ksat=(1e-4,1e-4),theta_r=.02,cos_slope=1.):
    """Two-layer explicit matrix flux; no Richards convergence claim. Dry singularity rejected."""
    if not 0<dt<=300 or not 0<=theta_r<1 or not 0<cos_slope<=1:raise ValueError("step domain")
    d=[diagnose(x) for x in (a,b)];props=[]
    for i,x in enumerate((a,b)):
        p=1-d[i]["ice_kg_m2"]/(ICE_DENSITY*x["depth_m"])
        theta=d[i]["liquid_kg_m2"]/(WATER_DENSITY*x["depth_m"])
        if not 0<=theta_r<theta<=p:raise ValueError("outside unsaturated wet domain")
        se=(theta-theta_r)/(p-theta_r)
        h,k=constitutive(se,alpha[i],n[i],ksat[i]);props.append((h,k,theta,p))
    h0,k0,t0,p0=props[0];h1,k1,t1,p1=props[1]
    k=2*k0*k1/(k0+k1) if k0+k1 else 0.
    gradient=cos_slope+(h0-h1)/((a["depth_m"]+b["depth_m"])/2)
    raw=WATER_DENSITY*k*gradient*dt
    donor=0 if raw>=0 else 1;receiver=1-donor
    layers=[dict(a),dict(b)]
    mobile=max(0.,d[donor]["liquid_kg_m2"]-theta_r*layers[donor]["depth_m"]*WATER_DENSITY)
    capacity=max(0.,d[receiver]["air_volume_m3_m2"]*ICE_DENSITY)
    # Reject rather than clip an unstable requested flux.
    if abs(raw)>min(mobile,capacity)+1e-10:return {"status":"TIMESTEP_OR_CAPACITY_REJECTED","raw_flux_kg_m2":raw}
    for i,sign in ((0,-1),(1,1)):
        layers[i]["mass_kg_m2"]+=sign*raw;layers[i]["enthalpy_j_m2"]+=sign*LF*raw
    geometry(layers)
    m,e=totals(layers);m0,e0=totals((a,b))
    if abs(m-m0)>1e-8 or abs(e-e0)>1e-5:raise ArithmeticError("interface conservation")
    return {"status":"COMPLETE","flux_kg_m2":raw,"head_m":[h0,h1],"conductivity_m_s":[k0,k1],"gradient":gradient,"layers":layers,"mass_residual":m-m0,"energy_residual":e-e0}

def run():
    rows=[]
    for al in (5.,10.,20.):
        for n in (1.5,2.,3.):
            for se in (.1,.3,.5,.9,1.):
                h,k=constitutive(se,al,n,1e-4);rows.append({"alpha_m_inverse":al,"n":n,"se":se,"head_m":h,"k_m_s":k})
    a={"mass_kg_m2":40.,"depth_m":.15,"conductivity_w_m_k":.2,"enthalpy_j_m2":10*LF}
    b={"mass_kg_m2":60.,"depth_m":.3,"conductivity_w_m_k":.3,"enthalpy_j_m2":15*LF}
    cases=[]
    for label,pair in (("DRIER_LOWER",(a,{**b,"enthalpy_j_m2":8*LF})),("DRIER_UPPER",({**a,"enthalpy_j_m2":5*LF},{**b,"enthalpy_j_m2":25*LF}))):
        for dt in (60,10,1):
            cases.append({"case":label,"dt":dt,**interface(*pair,dt)})
    calonne=[]
    for rho in (200.,300.,450.):
        for ssa in (10.,30.,50.):
            radius=3/(ssa*ICE_DENSITY)
            permeability=3*radius**2*math.exp(-.013*rho)
            calonne.append({"dry_density_kg_m3":rho,"ssa_m2_kg":ssa,"equivalent_radius_m":radius,"intrinsic_permeability_m2":permeability,"ksat_m_s":permeability*WATER_DENSITY*9.81/.001792})
    return {"schema":"geo-obs-h11-capillary-sensitivity/0.1","calonne_sensitivity":calonne,"curves":rows,"interface_cases":cases,"operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Prescribed alpha,n,Ksat not fitted to CAAML. Residual water volumetric, not mass fraction. Explicit two-cell matrix flux only; no full Richards solver or preferential flow."]}
def self_test():
    assert constitutive(1,10,2,1e-4)==(0.,1e-4)
    h,k=constitutive(.5,10,2,1e-4);assert h<0 and 0<k<1e-4
    d=run();assert any(x.get("flux_kg_m2",0)<0 for x in d["interface_cases"]) and any(x.get("flux_kg_m2",0)>0 for x in d["interface_cases"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run();d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
if __name__=="__main__":main()
