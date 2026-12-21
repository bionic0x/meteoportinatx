#!/usr/bin/env python3
"""Conditional slope-normal H11 with explicit signed solid vapor and precipitation enthalpy."""
import argparse
import json
import math
from pathlib import Path
from alp_h11_layer_enthalpy import advance, diagnose, geometry
from alp_surface_energy import CI, LF, LS, SIGMA
from geo05_grandvalira_turbulent_interval import turbulent
from alp_h10_ifs72_coupled_replay import interpolate
from alp_ifs72_precipitation_partition import bounds
from geo_obs_atmospheric_packing_audit import source_receipt, RECEIPT_SHA
from geo_obs_slope_coupling import source, basis, RECEIPT_SHA as RAD_SHA
from geo_obs_spatial_operator import canonical,sha

DURATION=10800
SWE=120.
T0=-8.
DENSITY=300.
FRESH_DENSITY=150.
CAP=.05
COEFFICIENT=.002
MODES=("SNOW_ONLY","NON_SNOW_AS_RAIN_0C")

def totals(layers):
    return math.fsum(x["mass_kg_m2"] for x in layers),math.fsum(x["enthalpy_j_m2"] for x in layers)

def exchange(layers,met,sw,lw,snow,rain,dt):
    """No step committed if invalid. Vapor solid phase only; no percolation or runoff."""
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (sw,lw,snow,rain,dt)) or min(sw,lw,snow,rain)<0 or not 0<dt<=300:
        raise ValueError("invalid forcing")
    old=diagnose(layers[0]);ts=old["temperature_c"]
    sensible,latent,rate=turbulent(met["air_c"],met["dewpoint_c"],met["pressure_hpa"],met["wind_ms"],ts,COEFFICIENT)
    dm=rate*dt
    if old["liquid_kg_m2"]>1e-10 and dm!=0:
        return {"status":"WET_VAPOR_PHASE_UNRESOLVED"}
    if old["ice_kg_m2"]+min(dm,0.)<=0:
        return {"status":"ICE_RESERVOIR_DEPLETED"}
    if not math.isclose(latent*dt,LS*dm,rel_tol=1e-10,abs_tol=1e-8):
        raise ArithmeticError("latent identity")
    # Snow arrives at prescribed min(air,0); residual precipitation only in explicitly labelled rain scenario.
    snow_e=snow*CI*min(0.,met["air_c"])
    vapor_e=dm*CI*ts
    rain_e=rain*LF
    top=layers[0];rho=old["ice_kg_m2"]/top["depth_m"]
    depth=top["depth_m"]+snow/FRESH_DENSITY+(dm/FRESH_DENSITY if dm>=0 else dm/rho)
    moved=[{**top,"mass_kg_m2":top["mass_kg_m2"]+dm+snow+rain,
                 "depth_m":depth,"enthalpy_j_m2":top["enthalpy_j_m2"]+vapor_e+snow_e+rain_e},*layers[1:]]
    q=.2*sw+.99*(lw-SIGMA*(ts+273.15)**4)+sensible+latent
    try:
        geometry(moved)
        result=advance(moved,surface_flux_w_m2=q,ground_flux_w_m2=0.,dt_seconds=dt)
    except ValueError:
        return {"status":"MASS_GEOMETRY_PHASE_DOMAIN"}
    if result["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM":
        return {"status":result["status"]}
    new=result["layers"]
    if any(diagnose(x)["liquid_kg_m2"]>CAP*x["mass_kg_m2"]+1e-10 for x in new):
        return {"status":"RETENTION_LIMIT_NO_DRAINAGE_MODEL"}
    m0,e0=totals(layers);m1,e1=totals(new)
    external=q*dt+vapor_e+snow_e+rain_e
    mr=m1-m0-dm-snow-rain;er=e1-e0-external
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("mass/enthalpy closure")
    return {"status":"COMPLETE","layers":new,"vapor":dm,"snow":snow,"rain":rain,
            "radiative_j_m2":(.2*sw+.99*(lw-SIGMA*(ts+273.15)**4))*dt,
            "sensible_j_m2":sensible*dt,"latent_j_m2":latent*dt,
            "vapor_advected_j_m2":vapor_e,"snow_advected_j_m2":snow_e,"rain_advected_j_m2":rain_e,
            "external_j_m2":external,"mass_residual":mr,"energy_residual":er}

def simulate(area,slope,sw,lw,a,b,snow,non_snow,mode,dt=300):
    if mode not in MODES or DURATION%dt:raise ValueError("scenario")
    c,facet=basis(area,slope)
    layers=[{"mass_kg_m2":SWE*c*f,"depth_m":SWE/DENSITY*c*f,"conductivity_w_m_k":k,
             "enthalpy_j_m2":SWE*c*f*CI*T0} for f,k in ((.25,.2),(.75,.3))]
    m0,e0=totals(layers);elapsed=0
    sums={k:[] for k in ("vapor","snow","rain","radiative_j_m2","sensible_j_m2","latent_j_m2",
                        "vapor_advected_j_m2","snow_advected_j_m2","rain_advected_j_m2","external_j_m2")}
    reason="COMPLETE"
    for o in range(0,DURATION,dt):
        met=interpolate(a,b,(o+dt/2)/DURATION)
        try:
            row=exchange(layers,met,sw,lw,snow*c*dt/DURATION,
                         non_snow*c*dt/DURATION if mode==MODES[1] else 0.,dt)
        except ValueError:
            reason="FORCING_OUTSIDE_DOMAIN";break
        if row["status"]!="COMPLETE":
            reason=row["status"];break
        layers=row["layers"];elapsed+=dt
        for k in sums:sums[k].append(row[k])
    s={k:math.fsum(v) for k,v in sums.items()}
    m1,e1=totals(layers)
    mr=(m1-m0-s["vapor"]-s["snow"]-s["rain"])*facet
    er=(e1-e0-s["external_j_m2"])*facet
    if abs(mr)>max(1e-5,1e-12*m0*facet) or abs(er)>max(.1,1e-12*abs(e0*facet)):
        raise ArithmeticError("extensive trajectory closure")
    return {"status":reason,"elapsed_seconds":elapsed,"planar_area_m2":area,"facet_area_m2":facet,
            "initial_mass_kg":m0*facet,"final_mass_kg":m1*facet,"initial_enthalpy_j":e0*facet,
            "final_enthalpy_j":e1*facet,"terms_slope_m2":s,
            "omitted_non_snow_horizontal_kg_m2":non_snow*elapsed/DURATION if mode==MODES[0] else 0.,
            "mass_residual_kg":mr,"energy_residual_j":er,"last_supported_layers":layers,
            "final_swe_horizontal":m1/c if elapsed==DURATION and reason=="COMPLETE" else None,
            "final_top_layer_c":diagnose(layers[0])["temperature_c"] if elapsed==DURATION and reason=="COMPLETE" else None}

def run(rad_archive=None,native_archive=None):
    rad=source(rad_archive);native=source_receipt(native_archive)
    nodes={}
    for key,v in native["provenance"]["target_nodes"].items():
        a,b=(v["atmospheric_endpoints"][str(h)] for h in (3,6))
        witness=next(w for w in bounds(v["precipitation_cumulative_mm_and_error"])["joint_witnesses"] if w["name"]=="min_snow")
        p=witness["intervals"][1]
        if (p["start_h"],p["end_h"])!=(3,6) or a is None or b is None:raise ValueError("native interval missing")
        nodes[key]={"a":a,"b":b,"precipitation_joint_witness":p}
    out=[]
    for site in rad["rows"]:
        cells={x["cell_id"]:x for x in site["cells"]}
        s=next(x for x in site["scenarios"] if (x["fraction"],x["surrounding_albedo"],x["surrounding_c"],x["horizon_method"])==(.5,.8,-10.,"linear"))
        cases={}
        for mode in MODES:
            rows=[]
            for x in s["fields"]:
                cell=cells[x["cell_id"]]
                if not cell["native_full_support"] or cell["area_m2"]!=x["area_m2"]:raise ValueError("support mismatch")
                n=nodes["%.2f:%.2f"%tuple(cell["native_node"])];p=n["precipitation_joint_witness"]
                rows.append({"cell_id":x["cell_id"],**simulate(x["area_m2"],cell["slope_deg"],
                    x["incoming_sw_w_m2_bounds"][0],x["incoming_lw_w_m2"],n["a"],n["b"],
                    p["snow_mm"],p["non_snow_mm"],mode)})
            done=[x for x in rows if x["status"]=="COMPLETE"]
            area=math.fsum(x["planar_area_m2"] for x in done)
            cases[mode]={"complete":len(done),"attempted":len(rows),"coverage_pct_domain":100*area/site["domain_area_m2"],
                "termination_counts":{k:sum(x["status"]==k for x in rows) for k in sorted({x["status"] for x in rows})},
                "max_abs_mass_residual_kg":max(abs(x["mass_residual_kg"]) for x in rows),
                "max_abs_energy_residual_j":max(abs(x["energy_residual_j"]) for x in rows),
                "mean_final_swe_horizontal":math.fsum(x["final_swe_horizontal"]*x["planar_area_m2"] for x in done)/area if area else None,
                "fields":rows}
        out.append({"site":site["site"],"scenarios":cases})
    return {"schema":"geo-obs-h11-open-mass-replay/0.1","source_radiative_receipt":RAD_SHA,"source_native_receipt":RECEIPT_SHA,
            "nodes":nodes,"rows":out,"duration_seconds":DURATION,"operational":False,"physical_validation":False,"ledger_eligible":False,
            "limitations":["Synthetic initial SWE 120 mm, dry -8 C. Lower direct scenario, assumed beam fraction .5, not measured radiation.",
              "Top-layer temperature proxy, neutral bulk turbulence coefficient .002; solid vapor only. Stop wet-vapor cases before step.",
              "Native feasible minimum-snow witness, uniform allocation across three hours; non-snow omitted or hypothesized liquid at 0 C, not verified rain.",
              "Vertical precipitation converted by cos(slope); no wind redistribution. Fresh density 150, fixed conductivity, no compaction.",
              "No percolation/runoff; local 5% mass retention cap is conditional. Reject unsupported step and retain last supported state."]}

def self_test():
    a=(-8.,-10.,800.,0.,0.);lw=SIGMA*(T0+273.15)**4
    x=simulate(100.,60.,0.,lw,a,a,1.,.1,MODES[0])
    assert x["status"]=="COMPLETE" and math.isclose(x["final_swe_horizontal"],121.,abs_tol=1e-8)
    y=simulate(100.,60.,0.,lw,a,a,1.,.1,MODES[1])
    assert y["status"]=="COMPLETE" and math.isclose(y["final_swe_horizontal"],121.1,abs_tol=1e-8)
    assert max(abs(y["mass_residual_kg"]),abs(y["energy_residual_j"]))<.1
    l=[{"mass_kg_m2":30.,"depth_m":.1,"conductivity_w_m_k":.2,"enthalpy_j_m2":-30*CI*8}]
    met={"air_c":-8.,"dewpoint_c":-20.,"pressure_hpa":800.,"wind_ms":2.}
    sub=exchange(l,met,0.,lw,0.,0.,60)
    dep=exchange(l,{**met,"air_c":-5.,"dewpoint_c":-5.},0.,lw,0.,0.,60)
    assert sub["status"]==dep["status"]=="COMPLETE" and sub["vapor"]<0<dep["vapor"]
    wet=[{**l[0],"enthalpy_j_m2":LF*.5}]
    assert exchange(wet,met,0.,lw,0.,0.,60)["status"]=="WET_VAPOR_PHASE_UNRESOLVED"
    print("H11 slope mass, signed vapor, wet-phase rejection and precipitation enthalpy closure PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--rad",type=Path);p.add_argument("--native",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.out:p.error("--out required")
    r=run(a.rad,a.native);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,allow_nan=False);f.write("\n")
    for x in r["rows"]:print(x["site"],{k:{a:b for a,b in v.items() if a!="fields"} for k,v in x["scenarios"].items()})
    return 0
if __name__=="__main__":raise SystemExit(main())
