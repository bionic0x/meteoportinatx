#!/usr/bin/env python3
"""Synthetic drainage/refreezing stress tests separate from frozen field replay."""
import argparse
import json
import math
from pathlib import Path
from geo_obs_h11_wet_bucket import route,exchange,totals
from alp_h11_layer_enthalpy import diagnose
from alp_surface_energy import LF,CI
from geo_obs_spatial_operator import canonical,sha

def run():
    initial=[{"mass_kg_m2":30.,"depth_m":.15,"conductivity_w_m_k":.2,"enthalpy_j_m2":2*LF},
             {"mass_kg_m2":60.,"depth_m":.3,"conductivity_w_m_k":.3,"enthalpy_j_m2":-60*CI*5}]
    rows=[]
    for cap in (.03,.05,.10):
        wet=[{**initial[0],"mass_kg_m2":40.,"enthalpy_j_m2":12*LF},initial[1]]
        m0,e0=totals(wet);new,interfaces,runoff=route(wet,cap)
        m1,e1=totals(new)
        rows.append({"kind":"INSTANTANEOUS_BUCKET_PULSE","cap":cap,"incoming_liquid_kg_m2":10.,
                     "interface_kg_m2":interfaces,"runoff_kg_m2":runoff,"runoff_enthalpy_j_m2":LF*runoff,
                     "refrozen_in_lower_layer_kg_m2":diagnose(new[1])["ice_kg_m2"]-60.,
                     "mass_residual":m1-m0+runoff,"energy_residual":e1-e0+LF*runoff})
    met={"air_c":1.,"dewpoint_c":0.,"pressure_hpa":800.,"wind_ms":2.}
    for dt in (300,120,60):
        layers=initial;elapsed=0;runoff=[];energy=[];mass=[];flow=[]
        for _ in range(10800//dt):
            row=exchange(layers,met,250.,320.,0.,12*dt/10800,dt)
            if row["status"]!="COMPLETE":break
            layers=row["layers"];elapsed+=dt
            runoff.append(row["runoff"]);flow.append(row["internal_percolation"]);energy.append(row["external_j_m2"])
            mass.append(row["vapor"]+row["rain"]+row["snow"]-row["runoff"])
        a,b=totals(initial);c,d=totals(layers)
        mr=c-a-math.fsum(mass);er=d-b-math.fsum(energy)
        if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("stress closure")
        rows.append({"kind":"SYNTHETIC_RAIN_ON_SNOW","dt_seconds":dt,"elapsed_seconds":elapsed,"status":"COMPLETE" if elapsed==10800 else row["status"],
                     "runoff_kg_m2":math.fsum(runoff),"internal_percolation_kg_m2":math.fsum(flow),
                     "mass_residual":mr,"energy_residual":er})
    return {"schema":"geo-obs-h11-wet-stress/0.1","rows":rows,"operational":False,"physical_validation":False,
            "ledger_eligible":False,"limitations":["Synthetic stress only; no hydraulic calibration or independent field validation."]}

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=run();d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,indent=2,allow_nan=False);f.write("\n")
    print("Stress",d["rows"])
if __name__=="__main__":main()
