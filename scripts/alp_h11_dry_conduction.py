"""H11-E1: conservative dry multilayer conduction, research only."""
import argparse
import json
import math
from pathlib import Path

from geo05_grandvalira_liquid_retention import CI
from geo05_snow_density_volume import ICE_DENSITY


def finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def layer_properties(layers):
    if not isinstance(layers,(list,tuple)) or not 1<=len(layers)<=100:
        raise ValueError("one to 100 layers required")
    mass,depth,k,temp=[],[],[],[]
    for layer in layers:
        m,rho,conductivity,t=(layer.get(key) for key in
            ("mass_kg_m2","density_kg_m3","conductivity_w_m_k","temperature_c"))
        if not all(finite(v) for v in (m,rho,conductivity,t)):
            raise ValueError("missing or nonfinite layer state")
        if not (m>0 and 0<rho<=ICE_DENSITY and conductivity>0 and -50<=t<=0):
            raise ValueError("layer outside dry thermal domain")
        mass.append(m)
        depth.append(m/rho)
        k.append(conductivity)
        temp.append(t)
    capacities=[m*CI for m in mass]
    # Series thermal resistance from one cell center to the next.
    conductances=[1/(depth[i]/(2*k[i])+depth[i+1]/(2*k[i+1]))
                  for i in range(len(mass)-1)]
    if not all(finite(x) and x>0 for x in depth+capacities+conductances):
        raise ValueError("invalid derived thermal geometry")
    return mass,depth,capacities,conductances,temp


def solve_temperatures(c,g,t,dt_seconds,*,surface_flux_w_m2=0.,ground_flux_w_m2=0.,
                       surface_conductance=0.,surface_temperature=0.,
                       ground_conductance=0.,ground_temperature=0.):
    """Internal linear system; caller validates inputs and phase domain."""
    n=len(t)
    diag=[c[i]/dt_seconds+(g[i-1] if i else 0)+(g[i] if i<n-1 else 0) for i in range(n)]
    rhs=[c[i]*t[i]/dt_seconds for i in range(n)]
    diag[0]+=surface_conductance
    diag[-1]+=ground_conductance
    rhs[0]+=surface_flux_w_m2+surface_conductance*surface_temperature
    rhs[-1]+=ground_flux_w_m2+ground_conductance*ground_temperature
    # Thomas solver: strictly diagonally dominant positive heat capacities.
    for i in range(1,n):
        factor=-g[i-1]/diag[i-1]
        diag[i]+=factor*g[i-1]
        rhs[i]-=factor*rhs[i-1]
    result=[0.]*n
    result[-1]=rhs[-1]/diag[-1]
    for i in range(n-2,-1,-1):
        result[i]=(rhs[i]+g[i]*result[i+1])/diag[i]
    if not all(finite(x) for x in result):
        raise ArithmeticError("nonfinite solution")
    return result


def advance(layers, *, surface_flux_w_m2, ground_flux_w_m2, dt_seconds):
    """Backward Euler finite-volume heat diffusion. Both external fluxes
    positive INTO the column. Fixed dry mass, geometry and conductivity.
    Reject steps outside the dry phase domain without mutating input.
    """
    if not all(finite(x) for x in (surface_flux_w_m2,ground_flux_w_m2,dt_seconds)) or dt_seconds<=0:
        raise ValueError("invalid boundary flux or timestep")
    mass,depth,c,g,t=layer_properties(layers)
    n=len(t)
    result=solve_temperatures(c,g,t,dt_seconds,surface_flux_w_m2=surface_flux_w_m2,
                              ground_flux_w_m2=ground_flux_w_m2)
    if not all(finite(x) for x in result):
        raise ArithmeticError("nonfinite solution")
    if any(x>0 or x< -50 for x in result):
        return {"status":"UNKNOWN_OUTSIDE_DRY_DOMAIN","advanced_seconds":0,"layers":None,
                "energy_residual_j_m2":None}
    flux=[g[i]*(result[i]-result[i+1]) for i in range(n-1)]
    change=[c[i]*(result[i]-t[i]) for i in range(n)]
    local=[change[i]-dt_seconds*((surface_flux_w_m2 if i==0 else flux[i-1])
                               +(ground_flux_w_m2 if i==n-1 else -flux[i]))
           for i in range(n)]
    external=dt_seconds*(surface_flux_w_m2+ground_flux_w_m2)
    residual=math.fsum(change)-external
    scale=max(1.,abs(external),sum(abs(x) for x in change))
    if max(abs(residual),*(abs(x) for x in local))>max(1e-6,1e-10*scale):
        raise ArithmeticError("local or column energy closure failed")
    return {"status":"CONDITIONAL_DRY","advanced_seconds":dt_seconds,
            "layers":[{**x,"temperature_c":value} for x,value in zip(layers,result)],
            "mass_kg_m2":math.fsum(mass),"depth_m":math.fsum(depth),
            "interface_flux_w_m2":flux,"external_energy_j_m2":external,
            "energy_change_j_m2":math.fsum(change),"energy_residual_j_m2":residual,
            "max_layer_residual_j_m2":max(abs(x) for x in local)}


def analytical_pair(layers,seconds):
    """Exact insulated, two-cell solution for fixed properties."""
    _,_,c,g,t=layer_properties(layers)
    if len(c)!=2 or not finite(seconds) or seconds<0:
        raise ValueError("two layers and nonnegative time required")
    equilibrium=math.fsum(a*b for a,b in zip(c,t))/sum(c)
    diff=(t[0]-t[1])*math.exp(-g[0]*(1/c[0]+1/c[1])*seconds)
    return [equilibrium+c[1]/sum(c)*diff,equilibrium-c[0]/sum(c)*diff]


def replay():
    layers=[{"mass_kg_m2":20.,"density_kg_m3":200.,"conductivity_w_m_k":.15,"temperature_c":-10.},
            {"mass_kg_m2":80.,"density_kg_m3":400.,"conductivity_w_m_k":.4,"temperature_c":-2.}]
    seconds=6*3600
    exact=analytical_pair(layers,seconds)
    runs=[]
    for dt in (300,120,60):
        current=layers
        max_local=0.
        for _ in range(seconds//dt):
            row=advance(current,surface_flux_w_m2=0.,ground_flux_w_m2=0.,dt_seconds=dt)
            if row["status"]!="CONDITIONAL_DRY":
                raise ArithmeticError("insulated benchmark left dry domain")
            current=row["layers"]
            max_local=max(max_local,row["max_layer_residual_j_m2"])
        final=[x["temperature_c"] for x in current]
        residual=math.fsum(x["mass_kg_m2"]*CI*(y["temperature_c"]-x["temperature_c"])
                           for x,y in zip(layers,current))
        if abs(residual)>1e-5:
            raise ArithmeticError("whole trajectory conservation failed")
        runs.append({"dt_seconds":dt,"final_temperature_c":final,
                     "max_analytical_error_c":max(abs(a-b) for a,b in zip(final,exact)),
                     "energy_residual_j_m2":residual,"max_layer_residual_j_m2":max_local})
    if not runs[2]["max_analytical_error_c"]<runs[1]["max_analytical_error_c"]<runs[0]["max_analytical_error_c"]:
        raise ArithmeticError("benchmark timestep convergence failed")
    return {"schema":"alp-h11-dry-conduction/1","operational":False,"calibrated":False,
            "forcing":"SYNTHETIC","initial_layers":layers,"seconds":seconds,
            "analytical_temperature_c":exact,"runs":runs,
            "limitations":["Fixed dry layers, prescribed conductivity and density; no wet phase, compaction, mass transport or percolation.",
                           "Prescribed boundary fluxes, not a closed surface or ground energy balance.",
                           "Two-cell analytical benchmark validates discretization, not natural snowpack skill."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result["runs"]))
