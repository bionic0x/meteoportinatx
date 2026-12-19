"""H11-E2: implicit dry snow skin and prescribed soil thermal boundary."""
import argparse
import json
import math
from pathlib import Path

from alp_h11_dry_conduction import advance, finite, layer_properties, solve_temperatures
from alp_surface_energy import SIGMA
from geo05_grandvalira_liquid_retention import CI


def step(layers, *, dt_seconds, air_c, sw_down_w_m2, lw_down_w_m2, albedo,
         emissivity, sensible_w_m2_k, soil_c, soil_resistance_m2_k_w):
    """All fluxes positive into snow. Surface absorption only; no latent mass
    exchange or phase change. Prescribed soil reservoir, not a soil model.
    """
    args=(dt_seconds,air_c,sw_down_w_m2,lw_down_w_m2,albedo,emissivity,
          sensible_w_m2_k,soil_c,soil_resistance_m2_k_w)
    if not all(finite(x) for x in args) or not (
            dt_seconds>0 and -80<=air_c<=60 and -50<=soil_c<=40
            and sw_down_w_m2>=0 and lw_down_w_m2>=0 and 0<=albedo<=1
            and 0<=emissivity<=1 and sensible_w_m2_k>=0 and soil_resistance_m2_k_w>=0):
        raise ValueError("invalid boundary forcing")
    _,depth,c,g,t=layer_properties(layers)
    gs=2*layers[0]["conductivity_w_m_k"]/depth[0]
    gb=1/(depth[-1]/(2*layers[-1]["conductivity_w_m_k"])+soil_resistance_m2_k_w)
    def evaluate(skin):
        new=solve_temperatures(c,g,t,dt_seconds,surface_conductance=gs,
                               surface_temperature=skin,ground_conductance=gb,ground_temperature=soil_c)
        sw=(1-albedo)*sw_down_w_m2
        lw=emissivity*(lw_down_w_m2-SIGMA*(skin+273.15)**4)
        sensible=sensible_w_m2_k*(air_c-skin)
        conduction=gs*(skin-new[0])
        basal=gb*(soil_c-new[-1])
        return sw+lw+sensible-conduction,new,sw,lw,sensible,conduction,basal
    low,high=-50.,0.
    a,b=evaluate(low),evaluate(high)
    if a[0]<0 or b[0]>0:
        return {"status":"UNKNOWN_OUTSIDE_DRY_DOMAIN","advanced_seconds":0,"layers":None,
                "reason":"surface energy balance has no root in dry temperature domain",
                "surface_residual_at_0c_w_m2":b[0]}
    for _ in range(60):
        mid=(low+high)/2
        if evaluate(mid)[0]>0:
            low=mid
        else:
            high=mid
    skin=(low+high)/2
    residual,new,sw,lw,sensible,conduction,basal=evaluate(skin)
    if any(v>0 or v< -50 for v in new):
        return {"status":"UNKNOWN_OUTSIDE_DRY_DOMAIN","advanced_seconds":0,"layers":None,
                "reason":"layer phase or temperature outside dry domain"}
    # Independently reapply prescribed solved boundary fluxes through E1.
    row=advance(layers,surface_flux_w_m2=conduction,ground_flux_w_m2=basal,dt_seconds=dt_seconds)
    if row["status"]!="CONDITIONAL_DRY":
        return row
    if max(abs(x["temperature_c"]-v) for x,v in zip(row["layers"],new))>1e-8:
        raise ArithmeticError("boundary coupling differs from conservative E1")
    if abs(residual)>1e-8*max(1.,abs(sw),abs(lw),abs(sensible),abs(conduction)):
        raise ArithmeticError("skin energy closure failed")
    return {**row,"skin_temperature_c":skin,"shortwave_absorbed_w_m2":sw,
            "longwave_net_w_m2":lw,"sensible_w_m2":sensible,
            "surface_conduction_w_m2":conduction,"basal_conduction_w_m2":basal,
            "surface_energy_residual_w_m2":residual,"latent_exchange":"NOT_MODELLED",
            "soil_temperature_c":soil_c}


def replay():
    layers=[{"mass_kg_m2":20.,"density_kg_m3":200.,"conductivity_w_m_k":.15,"temperature_c":-10.},
            {"mass_kg_m2":80.,"density_kg_m3":400.,"conductivity_w_m_k":.4,"temperature_c":-2.}]
    forcing=dict(air_c=-6.,sw_down_w_m2=50.,lw_down_w_m2=235.,albedo=.8,
                 emissivity=.99,sensible_w_m2_k=8.,soil_c=-1.,soil_resistance_m2_k_w=.1)
    runs=[]
    for dt in (300,120,60):
        current=layers
        energy=[]
        max_skin=0.
        for _ in range(21600//dt):
            row=step(current,dt_seconds=dt,**forcing)
            if row["status"]!="CONDITIONAL_DRY":
                raise ArithmeticError("benchmark outside dry domain")
            current=row["layers"]
            energy.append(row["external_energy_j_m2"])
            max_skin=max(max_skin,abs(row["surface_energy_residual_w_m2"]))
        change=math.fsum(x["mass_kg_m2"]*CI*(y["temperature_c"]-x["temperature_c"])
                        for x,y in zip(layers,current))
        residual=change-math.fsum(energy)
        if abs(residual)>1e-5:
            raise ArithmeticError("trajectory energy closure failed")
        runs.append({"dt_seconds":dt,"final_temperature_c":[x["temperature_c"] for x in current],
                     "skin_temperature_c":row["skin_temperature_c"],
                     "energy_residual_j_m2":residual,"max_skin_residual_w_m2":max_skin})
    return {"schema":"alp-h11-dry-boundaries/1","operational":False,"calibrated":False,
            "forcing":"SYNTHETIC","boundary_inputs":forcing,"initial_layers":layers,"seconds":21600,
            "runs":runs,"limitations":["Prescribed soil temperature and resistance; not a coupled soil model.",
                "Shortwave surface absorption; no penetration, latent exchange, precipitation, phase change or mass evolution.",
                "Prescribed sensible coefficient, not calibrated; skin and cell-center temperatures distinct.",
                "No observational or predictive skill claim."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result["runs"]))
