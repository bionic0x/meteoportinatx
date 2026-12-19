#!/usr/bin/env python3
"""H11 conditional liquid bucket routing and phase-aware vapor. Original strict replay unchanged."""
import argparse
import json
import math
from pathlib import Path
from alp_h11_layer_enthalpy import advance, diagnose, geometry, WATER_DENSITY
from geo05_grandvalira_liquid_retention import state, LV
from geo05_snow_density_volume import ICE_DENSITY
from alp_surface_energy import CI, LF, LS, SIGMA
from geo05_grandvalira_turbulent_interval import turbulent
from alp_h10_ifs72_coupled_replay import interpolate
from alp_ifs72_precipitation_partition import bounds
from geo_obs_atmospheric_packing_audit import source_receipt, RECEIPT_SHA
from geo_obs_slope_coupling import source, basis, RECEIPT_SHA as RAD_SHA
from geo_obs_h11_mass_exchange import DURATION,SWE,T0,DENSITY,FRESH_DENSITY,CAP,COEFFICIENT,MODES,totals
from geo_obs_spatial_operator import canonical,sha

def route(layers,cap=CAP):
    """Gravity bucket: drain above mass-fraction cap or pore capacity, no rate claim."""
    if not 0<=cap<1:raise ValueError("invalid cap")
    old_m,old_e=totals(layers)
    current=[dict(x) for x in layers];interfaces=[];carry=0.
    for i,x in enumerate(current):
        x["mass_kg_m2"]+=carry;x["enthalpy_j_m2"]+=LF*carry
        ice,liq,_=state(x["mass_kg_m2"],x["enthalpy_j_m2"])
        if ice/ICE_DENSITY>x["depth_m"]+1e-12:raise ValueError("solid volume exceeded")
        retain=min(cap*ice/(1-cap),max(0.,(x["depth_m"]-ice/ICE_DENSITY)*WATER_DENSITY))
        carry=max(0.,liq-retain)
        x["mass_kg_m2"]-=carry;x["enthalpy_j_m2"]-=carry*LF
        d=diagnose(x)
        if d["liquid_kg_m2"]>cap*x["mass_kg_m2"]+1e-9:raise ArithmeticError("retention")
        interfaces.append(carry)
    m,e=totals(current)
    if abs(m-old_m+carry)>1e-8 or abs(e-old_e+carry*LF)>1e-5:
        raise ArithmeticError("routing closure")
    return current,interfaces,carry

def vapor_split(dm,ice,liq):
    if dm<0:
        liquid=max(dm,-liq)
        solid=dm-liquid
    else:
        liquid=dm if liq>1e-10 else 0.
        solid=dm-liquid
    if ice+solid<=0:raise ValueError("ice reservoir depleted")
    return solid,liquid

def exchange(layers,met,sw,lw,snow,rain,dt):
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (sw,lw,snow,rain,dt)) or min(sw,lw,snow,rain)<0 or not 0<dt<=300:
        raise ValueError("invalid forcing")
    old=diagnose(layers[0]);ts=old["temperature_c"]
    sensible,_,rate=turbulent(met["air_c"],met["dewpoint_c"],met["pressure_hpa"],met["wind_ms"],ts,COEFFICIENT)
    dm=rate*dt
    try:
        di,dl=vapor_split(dm,old["ice_kg_m2"],old["liquid_kg_m2"])
        latent_e=LS*di+LV*dl
        vapor_e=di*CI*ts+dl*LF
        snow_e=snow*CI*min(0.,met["air_c"]);rain_e=rain*LF
        top=layers[0];rho=old["ice_kg_m2"]/top["depth_m"]
        depth=top["depth_m"]+snow/FRESH_DENSITY+(di/FRESH_DENSITY if di>=0 else di/rho)
        moved=[{**top,"mass_kg_m2":top["mass_kg_m2"]+dm+snow+rain,
                     "depth_m":depth,"enthalpy_j_m2":top["enthalpy_j_m2"]+vapor_e+snow_e+rain_e},*layers[1:]]
        pre,p1,run1=route(moved)
        radiative=.2*sw+.99*(lw-SIGMA*(ts+273.15)**4)
        q=radiative+sensible+latent_e/dt
        result=advance(pre,surface_flux_w_m2=q,ground_flux_w_m2=0.,dt_seconds=dt)
        if result["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM":return {"status":result["status"]}
        new,p2,run2=route(result["layers"])
        geometry(new)
    except ValueError:
        return {"status":"MASS_GEOMETRY_PHASE_DOMAIN"}
    runoff=run1+run2;runoff_e=runoff*LF
    m0,e0=totals(layers);m1,e1=totals(new)
    external=q*dt+vapor_e+snow_e+rain_e-runoff_e
    mr=m1-m0-dm-snow-rain+runoff;er=e1-e0-external
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("wet mass/enthalpy closure")
    return {"status":"COMPLETE","layers":new,"vapor":dm,"solid_vapor":di,"liquid_vapor":dl,
            "snow":snow,"rain":rain,"runoff":runoff,"runoff_advected_j_m2":runoff_e,
            "internal_percolation":math.fsum(p1[:-1]+p2[:-1]),
            "radiative_j_m2":radiative*dt,"sensible_j_m2":sensible*dt,"latent_j_m2":latent_e,
            "vapor_advected_j_m2":vapor_e,"snow_advected_j_m2":snow_e,"rain_advected_j_m2":rain_e,
            "external_j_m2":external,"mass_residual":mr,"energy_residual":er}

def simulate(area,slope,sw,lw,a,b,snow,non_snow,mode,dt=300):
    if mode not in MODES or DURATION%dt:raise ValueError("scenario")
    c,facet=basis(area,slope)
    layers=[{"mass_kg_m2":SWE*c*f,"depth_m":SWE/DENSITY*c*f,"conductivity_w_m_k":k,
             "enthalpy_j_m2":SWE*c*f*CI*T0} for f,k in ((.25,.2),(.75,.3))]
    m0,e0=totals(layers);elapsed=0
    sums={k:[] for k in ("vapor","solid_vapor","liquid_vapor","snow","rain","runoff","runoff_advected_j_m2","internal_percolation","radiative_j_m2","sensible_j_m2","latent_j_m2",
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
    mr=(m1-m0-s["vapor"]-s["snow"]-s["rain"]+s["runoff"])*facet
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
                "total_runoff_kg_complete":math.fsum(x["terms_slope_m2"]["runoff"]*x["facet_area_m2"] for x in done),
                "total_internal_percolation_kg_complete":math.fsum(x["terms_slope_m2"]["internal_percolation"]*x["facet_area_m2"] for x in done),
                "mean_final_swe_horizontal":math.fsum(x["final_swe_horizontal"]*x["planar_area_m2"] for x in done)/area if area else None,
                "fields":rows}
        out.append({"site":site["site"],"scenarios":cases})
    return {"schema":"geo-obs-h11-wet-bucket-replay/0.1","source_radiative_receipt":RAD_SHA,"source_native_receipt":RECEIPT_SHA,
            "nodes":nodes,"rows":out,"duration_seconds":DURATION,"operational":False,"physical_validation":False,"ledger_eligible":False,
            "limitations":["Synthetic initial SWE 120 mm, dry -8 C. Lower direct scenario, assumed beam fraction .5, not measured radiation.",
              "Top-layer temperature proxy, neutral bulk turbulence coefficient .002; liquid-first evaporation, liquid condensation on wet surface, solid otherwise.",
              "Native feasible minimum-snow witness, uniform allocation across three hours; non-snow omitted or hypothesized liquid at 0 C, not verified rain.",
              "Vertical precipitation converted by cos(slope); no wind redistribution. Fresh density 150, fixed conductivity, no compaction.",
              "Instantaneous gravity bucket routing before and after conduction; 5% retained mass and available pore volume, bottom runoff carries LF at 0 C. No hydraulic travel time or preferential flow. Reject unsupported steps and retain last supported state."]}

def self_test():
    assert vapor_split(-3.,10.,2.)==(-1.,-2.)
    assert vapor_split(1.,10.,2.)==(0.,1.)
    assert vapor_split(1.,10.,0.)==(1.,0.)
    l=[{"mass_kg_m2":30.,"depth_m":.15,"conductivity_w_m_k":.2,"enthalpy_j_m2":10*LF},
       {"mass_kg_m2":60.,"depth_m":.3,"conductivity_w_m_k":.3,"enthalpy_j_m2":-60*CI*5}]
    new,flow,runoff=route(l)
    assert flow[0]>0 and runoff>0 and diagnose(new[1])["temperature_c"]==0
    m0,e0=totals(l);m1,e1=totals(new)
    assert abs(m1-m0+runoff)<1e-8 and abs(e1-e0+LF*runoff)<1e-5
    assert l[0]["enthalpy_j_m2"]==10*LF
    met={"air_c":-1.,"dewpoint_c":-5.,"pressure_hpa":800.,"wind_ms":2.}
    row=exchange(new,met,100.,300.,0.,.1,60)
    assert row["status"]=="COMPLETE" and row["liquid_vapor"]<0
    print("H11 wet phase, percolation/refreezing and runoff enthalpy closure PASS")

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
