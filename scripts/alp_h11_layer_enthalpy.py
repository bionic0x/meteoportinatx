"""H11-E3: fixed-mass layer enthalpy and conservative phase change."""
import argparse
import json
import math
from pathlib import Path

from alp_h11_dry_conduction import finite
from geo05_grandvalira_liquid_retention import CI, LF, state
from geo05_snow_density_volume import ICE_DENSITY

WATER_DENSITY=1000.


def diagnose(layer):
    m,d,k,e=(layer.get(key) for key in ("mass_kg_m2","depth_m","conductivity_w_m_k","enthalpy_j_m2"))
    if not all(finite(v) for v in (m,d,k,e)) or min(m,d,k)<=0:
        raise ValueError("invalid layer mass, geometry, conductivity or enthalpy")
    ice,liquid,temp=state(m,e)
    occupied=ice/ICE_DENSITY+liquid/WATER_DENSITY
    if occupied>d+1e-12:
        raise ValueError("ice and liquid exceed layer volume")
    return {"ice_kg_m2":ice,"liquid_kg_m2":liquid,"temperature_c":temp,
            "air_volume_m3_m2":max(0.,d-occupied)}


def geometry(layers):
    if not isinstance(layers,(list,tuple)) or not 1<=len(layers)<=100:
        raise ValueError("one to 100 layers required")
    diagnostics=[diagnose(x) for x in layers]
    g=[1/(a["depth_m"]/(2*a["conductivity_w_m_k"])+b["depth_m"]/(2*b["conductivity_w_m_k"]))
       for a,b in zip(layers,layers[1:])]
    capacities=[x["mass_kg_m2"]*CI for x in layers]
    if not all(finite(v) and v>0 for v in capacities+g):
        raise ValueError("invalid derived thermal geometry")
    limits=[c/((g[i-1] if i else 0)+(g[i] if i<len(g) else 0))
            for i,c in enumerate(capacities) if len(layers)>1]
    return diagnostics,g,min(limits) if limits else None


def advance(layers,*,surface_flux_w_m2,ground_flux_w_m2,dt_seconds,rejection_details=False):
    """Explicit enthalpy flux step, positive boundary flux into column.
    Internal exchange uses old temperatures; phase equilibrium per layer.
    No liquid transport, mass change, or geometry update.
    """
    if not all(finite(x) for x in (surface_flux_w_m2,ground_flux_w_m2,dt_seconds)) or dt_seconds<=0:
        raise ValueError("invalid boundary flux or timestep")
    old,g,limit=geometry(layers)
    if limit is not None and dt_seconds>limit:
        return {"status":"UNKNOWN_TIMESTEP_LIMIT","advanced_seconds":0,"layers":None,
                "max_explicit_dt_seconds":limit}
    flux=[k*(a["temperature_c"]-b["temperature_c"]) for k,a,b in zip(g,old,old[1:])]
    increments=[dt_seconds*((surface_flux_w_m2 if i==0 else flux[i-1])
                            +(ground_flux_w_m2 if i==len(layers)-1 else -flux[i]))
                for i in range(len(layers))]
    new=[{**x,"enthalpy_j_m2":x["enthalpy_j_m2"]+de} for x,de in zip(layers,increments)]
    try:
        diagnostic=[diagnose(x) for x in new]
    except ValueError as exc:
        failure={"status":"UNKNOWN_OUTSIDE_PHASE_DOMAIN","advanced_seconds":0,"layers":None,
                 "reason":str(exc)}
        if rejection_details:
            invalid=[]
            for i,layer in enumerate(new):
                try:
                    diagnose(layer)
                except ValueError as err:
                    invalid.append({"index":i,"reason":str(err),"state":layer})
            failure["invalid_layers"]=invalid
        return failure
    changes=[b["enthalpy_j_m2"]-a["enthalpy_j_m2"] for a,b in zip(layers,new)]
    external=dt_seconds*(surface_flux_w_m2+ground_flux_w_m2)
    residual=math.fsum(changes)-external
    local=max(abs(a-b) for a,b in zip(changes,increments))
    phase=[b["liquid_kg_m2"]-a["liquid_kg_m2"] for a,b in zip(old,diagnostic)]
    mass_residual=math.fsum(x["ice_kg_m2"]+x["liquid_kg_m2"]-l["mass_kg_m2"]
                            for x,l in zip(diagnostic,new))
    if (not all(finite(v) for v in (residual,local,mass_residual))
            or max(abs(residual),local)>max(1e-6,1e-10*max(1.,abs(external),sum(map(abs,changes))))
            or abs(mass_residual)>1e-8):
        raise ArithmeticError("phase, layer or column conservation failed")
    return {"status":"CONDITIONAL_PHASE_EQUILIBRIUM","advanced_seconds":dt_seconds,
            "layers":new,"diagnostics":diagnostic,"interface_flux_w_m2":flux,
            "max_explicit_dt_seconds":limit,"external_energy_j_m2":external,
            "energy_residual_j_m2":residual,"max_layer_residual_j_m2":local,
            "mass_residual_kg_m2":mass_residual,"melt_kg_m2":math.fsum(max(0.,v) for v in phase),
            "refreeze_kg_m2":math.fsum(max(0.,-v) for v in phase)}


def replay():
    layers=[{"mass_kg_m2":20.,"depth_m":.1,"conductivity_w_m_k":.15,"enthalpy_j_m2":-20*CI*2},
            {"mass_kg_m2":80.,"depth_m":.2,"conductivity_w_m_k":.4,"enthalpy_j_m2":2*LF}]
    runs=[]
    for dt in (300,120,60):
        current=layers
        melt,refreeze,energy=[],[],[]
        for sec in range(0,21600,dt):
            # Two hours warming, then four hours cooling.
            row=advance(current,surface_flux_w_m2=40. if sec<7200 else -35.,
                        ground_flux_w_m2=-20.,dt_seconds=dt)
            if row["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM":
                raise ArithmeticError("phase benchmark outside model domain")
            current=row["layers"]
            melt.append(row["melt_kg_m2"])
            refreeze.append(row["refreeze_kg_m2"])
            energy.append(row["external_energy_j_m2"])
        residual=math.fsum(b["enthalpy_j_m2"]-a["enthalpy_j_m2"] for a,b in zip(layers,current))-math.fsum(energy)
        if abs(residual)>1e-5 or min(math.fsum(melt),math.fsum(refreeze))<=0:
            raise ArithmeticError("trajectory conservation or phase benchmark failed")
        runs.append({"dt_seconds":dt,"final_layers":current,"final_diagnostics":row["diagnostics"],
                     "melt_kg_m2":math.fsum(melt),"refreeze_kg_m2":math.fsum(refreeze),
                     "energy_residual_j_m2":residual})
    return {"schema":"alp-h11-layer-enthalpy/1","operational":False,"calibrated":False,
            "forcing":"SYNTHETIC","initial_layers":layers,"seconds":21600,"runs":runs,
            "limitations":["Fixed layer mass, depth and conductivity, prescribed boundary fluxes.",
                           "Local phase equilibrium, no percolation, drainage, latent vapor exchange or compaction.",
                           "All-liquid or volume-violating states unsupported; no clipping or consumed rejected step.",
                           "Explicit thermal stability limit; not yet coupled to the E2 nonlinear skin solver."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result["runs"]))
