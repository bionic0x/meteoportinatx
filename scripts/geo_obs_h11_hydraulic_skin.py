#!/usr/bin/env python3
"""Finite-rate gravity drainage + explicit energy-balance skin, experimental H11."""
import argparse,json,math
from pathlib import Path
from alp_h11_layer_enthalpy import diagnose,advance,geometry,WATER_DENSITY
from geo05_snow_density_volume import ICE_DENSITY
from geo05_grandvalira_liquid_retention import LV
from alp_surface_energy import CI,LF,LS,SIGMA
from geo05_grandvalira_turbulent_interval import turbulent
from geo_obs_h11_wet_bucket import vapor_split
from geo_obs_h11_mass_exchange import totals,FRESH_DENSITY,COEFFICIENT,DURATION,MODES,SWE,T0,DENSITY
from geo_obs_slope_coupling import source,basis
from geo_obs_atmospheric_packing_audit import source_receipt
from alp_ifs72_precipitation_partition import bounds
from alp_h10_ifs72_coupled_replay import interpolate
from geo_obs_spatial_operator import canonical,sha

def hydraulic(layers,dt,*,ksat=1e-4,irreducible=.05,power=3.,cos_slope=1.):
    """Gravity-only finite volume flux; no pressure gradient, calibrated K or Richards claim."""
    if not all(math.isfinite(x) for x in (dt,ksat,irreducible,power,cos_slope)) or not(0<dt<=300 and ksat>=0 and 0<=irreducible<1 and power>=1 and 0<cos_slope<=1):raise ValueError("hydraulic domain")
    old=[diagnose(x) for x in layers];new=[dict(x) for x in layers];flow=[0.]*len(layers)
    # Bottom-up donor fluxes based on old liquid, no same-step cascade through multiple layers.
    for i in reversed(range(len(layers))):
        x=layers[i];d=old[i];liq=d["liquid_kg_m2"];ice=d["ice_kg_m2"]
        pore=max(0.,x["depth_m"]-ice/ICE_DENSITY)*WATER_DENSITY
        residual=min(pore,irreducible*ice/(1-irreducible))
        mobile=max(0.,liq-residual)
        se=mobile/(pore-residual) if pore>residual else 0.
        amount=min(mobile,WATER_DENSITY*ksat*max(0.,min(1.,se))**power*cos_slope*dt)
        if i+1<len(layers):
            receiver=diagnose(new[i+1])
            # Conservative capacity: only existing air volume; refreezing can take extra volume.
            amount=min(amount,receiver["air_volume_m3_m2"]*ICE_DENSITY)
        new[i]["mass_kg_m2"]-=amount;new[i]["enthalpy_j_m2"]-=LF*amount
        if i+1<len(layers):
            new[i+1]["mass_kg_m2"]+=amount;new[i+1]["enthalpy_j_m2"]+=LF*amount
        flow[i]=amount
    geometry(new)
    for i,(before,after) in enumerate(zip(layers,new)):
        net=(flow[i-1] if i else 0.)-flow[i]
        if abs(after["mass_kg_m2"]-before["mass_kg_m2"]-net)>1e-8 or abs(after["enthalpy_j_m2"]-before["enthalpy_j_m2"]-LF*net)>1e-5:
            raise ArithmeticError("local hydraulic closure")
    m,e=totals(new);m0,e0=totals(layers);drain=flow[-1]
    if abs(m-m0+drain)>1e-8 or abs(e-e0+LF*drain)>1e-5:raise ArithmeticError("hydraulic closure")
    return new,flow,drain

def skin(layers,met,sw,lw,dt,*,absorptivity=.2,mixed_zero=False):
    """Zero heat capacity skin; explicit old top-layer conduction, phase complementarity."""
    if not math.isfinite(absorptivity) or not 0<=absorptivity<=1:raise ValueError("absorptivity domain")
    top=layers[0];d=diagnose(top);t=d["temperature_c"];g=2*top["conductivity_w_m_k"]/top["depth_m"]
    def evaluate(ts,wet):
        sensible,_,rate=turbulent(met["air_c"],met["dewpoint_c"],met["pressure_hpa"],met["wind_ms"],ts,COEFFICIENT)
        dm=rate*dt
        di,dl=vapor_split(dm,d["ice_kg_m2"],d["liquid_kg_m2"] if wet else 0.)
        rad=absorptivity*sw+.99*(lw-SIGMA*(ts+273.15)**4)
        latent=(LS*di+LV*dl)/dt
        q=rad+sensible+latent;cond=g*(ts-t)
        return {"skin_c":ts,"solid_vapor":di,"liquid_vapor":dl,"radiative":rad,"sensible":sensible,
            "latent":latent,"net":q,"conduction":cond,"residual":q-cond}
    zero=evaluate(0.,d["liquid_kg_m2"]>1e-10)
    if zero["residual"]>=0:
        return {**zero,"melt_energy_w_m2":zero["residual"],"balance_residual_w_m2":0.,"phase":"MELTING_LIMIT"}
    low,high=-50.,0.;a,b=evaluate(low,False),evaluate(high,False)
    if mixed_zero and zero["residual"]<0<b["residual"]:
        # Condensation at 0 C: all-liquid deposition falls short and all-solid overshoots. The exact
        # closure is the solid fraction with zero residual; no parameter, vapor mass unchanged.
        w=-zero["residual"]/(b["residual"]-zero["residual"])
        row={k:(1-w)*zero[k]+w*b[k] for k in zero}
        if abs(row["residual"])>1e-7:raise ArithmeticError("mixed skin residual")
        return {**row,"melt_energy_w_m2":0.,"balance_residual_w_m2":row["residual"],"phase":"MIXED_DEPOSITION_ZERO"}
    if a["residual"]<0 or b["residual"]>0:return None
    for _ in range(42):
        mid=(low+high)/2
        if evaluate(mid,False)["residual"]>0:low=mid
        else:high=mid
    row=evaluate((low+high)/2,False)
    if abs(row["residual"])>1e-7:raise ArithmeticError("skin residual")
    return {**row,"melt_energy_w_m2":0.,"balance_residual_w_m2":row["residual"],"phase":"SUBFREEZING_ROOT"}

def step(layers,met,sw,lw,snow,rain,dt,*,ksat=1e-4,cos_slope=1.,absorptivity=.2,routing=None,ground_flux_w_m2=0.,rejection_details=False,mixed_zero=False):
    if not math.isfinite(ground_flux_w_m2):raise ValueError("ground flux domain")
    # Optional shadow routing returns (layers, per-interface flows, basal export).
    # Existing frozen default retains identical operations and constants.
    def drain(state,seconds):
        if routing is None:return hydraulic(state,seconds,ksat=ksat,cos_slope=cos_slope)
        return routing(state,seconds,cos_slope=cos_slope)
    try:
        # Split-step drainage creates pore space before the external mass input.
        pre,f0,r0=drain(layers,dt/2)
        # Pass the option only when requested: frozen audits replace skin() with its original signature.
        sk=skin(pre,met,sw,lw,dt,absorptivity=absorptivity,**({"mixed_zero":True} if mixed_zero else {}))
        if sk is None:return {"status":"SKIN_ROOT_UNSUPPORTED"}
        old=diagnose(pre[0]);di,dl=sk["solid_vapor"],sk["liquid_vapor"];dm=di+dl
        if old["ice_kg_m2"]+di<=0:return {"status":"ICE_DEPLETED"}
        # Advected vapor at skin temperature, not old layer temperature.
        vapor_e=di*CI*sk["skin_c"]+dl*LF
        snow_e=snow*CI*min(0.,met["air_c"]);rain_e=rain*LF
        top=pre[0];rho=old["ice_kg_m2"]/top["depth_m"]
        depth=top["depth_m"]+snow/FRESH_DENSITY+(di/FRESH_DENSITY if di>=0 else di/rho)
        moved=[{**top,"mass_kg_m2":top["mass_kg_m2"]+dm+snow+rain,
                 "depth_m":depth,"enthalpy_j_m2":top["enthalpy_j_m2"]+vapor_e+snow_e+rain_e},*pre[1:]]
        geometry(moved)
        # Both conductive transfer and melt excess enter top enthalpy once, no duplicate latent/melt term.
        row=advance(moved,surface_flux_w_m2=sk["net"],ground_flux_w_m2=ground_flux_w_m2,dt_seconds=dt,
                    **({"rejection_details":True} if rejection_details else {}))
        if row["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM":
            failure={"status":row["status"]}
            if rejection_details:
                failure.update(reason=row.get("reason"),phase_trial_layers=moved,
                               surface_flux_w_m2=sk["net"],ground_flux_w_m2=ground_flux_w_m2,
                               max_explicit_dt_seconds=row.get("max_explicit_dt_seconds"),
                               invalid_layers=row.get("invalid_layers"))
            return failure
        new,f1,r1=drain(row["layers"],dt/2)
    except ValueError as exc:
        failure={"status":"MASS_GEOMETRY_PHASE_DOMAIN"}
        if rejection_details:
            failure["reason"]=str(exc)
        return failure
    runoff=r0+r1;external=sk["net"]*dt+vapor_e+snow_e+rain_e-LF*runoff
    if ground_flux_w_m2!=0.:external+=ground_flux_w_m2*dt
    m,e=totals(new);m0,e0=totals(layers);mr=m-m0-dm-snow-rain+runoff;er=e-e0-external
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("coupled closure")
    return {"status":"COMPLETE","layers":new,"skin":sk,"vapor":dm,"snow":snow,"rain":rain,"runoff":runoff,
        "internal_percolation":math.fsum(f0[:-1]+f1[:-1]),"external_j_m2":external,
        "radiative_j_m2":sk["radiative"]*dt,"sensible_j_m2":sk["sensible"]*dt,"latent_j_m2":sk["latent"]*dt,
        "vapor_advected_j_m2":vapor_e,"snow_advected_j_m2":snow_e,"rain_advected_j_m2":rain_e,"runoff_advected_j_m2":LF*runoff,
        "conductive_j_m2":sk["conduction"]*dt,"melt_excess_j_m2":sk["melt_energy_w_m2"]*dt,
        "mass_residual":mr,"energy_residual":er}

def simulate(area,slope,sw,lw,a,b,snow,rain,dt=300,ksat=1e-4,initial=None):
    c,facet=basis(area,slope)
    layers=initial if initial is not None else [{"mass_kg_m2":SWE*c*f,"depth_m":SWE/DENSITY*c*f,"conductivity_w_m_k":k,
        "enthalpy_j_m2":SWE*c*f*CI*T0} for f,k in ((.25,.2),(.75,.3))]
    m0,e0=totals(layers);elapsed=0;terms={k:[] for k in ("vapor","snow","rain","runoff","internal_percolation","external_j_m2","radiative_j_m2","sensible_j_m2","latent_j_m2",
        "vapor_advected_j_m2","snow_advected_j_m2","rain_advected_j_m2","runoff_advected_j_m2","conductive_j_m2","melt_excess_j_m2")}
    skins=[];res=[];reason="COMPLETE"
    for o in range(0,DURATION,dt):
        met=interpolate(a,b,(o+dt/2)/DURATION)
        row=step(layers,met,sw,lw,snow*c*dt/DURATION,rain*c*dt/DURATION,dt,ksat=ksat,cos_slope=c)
        if row["status"]!="COMPLETE":reason=row["status"];break
        layers=row["layers"];elapsed+=dt
        for k in terms:terms[k].append(row[k])
        skins.append(row["skin"]["skin_c"]);res.append(abs(row["skin"]["balance_residual_w_m2"]))
    t={k:math.fsum(v) for k,v in terms.items()};m,e=totals(layers)
    if abs(t["external_j_m2"]-(sum(t[k] for k in ("radiative_j_m2","sensible_j_m2","latent_j_m2","vapor_advected_j_m2","snow_advected_j_m2","rain_advected_j_m2"))-t["runoff_advected_j_m2"]))>1e-5:
        raise ArithmeticError("external term identity")
    mr=(m-m0-t["vapor"]-t["snow"]-t["rain"]+t["runoff"])*facet
    er=(e-e0-t["external_j_m2"])*facet
    if abs(mr)>max(1e-5,m0*facet*1e-12) or abs(er)>max(.1,abs(e0*facet)*1e-12):raise ArithmeticError("trajectory extensive closure")
    return {"status":reason,"elapsed_seconds":elapsed,"area_m2":area,"facet_area_m2":facet,"terms_slope_m2":t,
            "mass_residual_kg":mr,"energy_residual_j":er,"skin_min_c":min(skins) if skins else None,"skin_max_c":max(skins) if skins else None,
            "max_skin_residual_w_m2":max(res) if res else None,"last_supported_layers":layers,"final_layers":layers if elapsed==DURATION else None}

def stress():
    initial=[{"mass_kg_m2":30.,"depth_m":.15,"conductivity_w_m_k":.2,"enthalpy_j_m2":2*LF},
             {"mass_kg_m2":60.,"depth_m":.3,"conductivity_w_m_k":.3,"enthalpy_j_m2":-60*CI*5}]
    rows=[]
    for k in (0.,1e-5,1e-4,1e-3):
        for dt in (300,120,60):
            a=(1.,0.,800.,2.,0.)
            rows.append({"ksat_m_s":k,"dt":dt,**simulate(1.,0.,250.,320.,a,a,0.,12.,dt,k,initial)})
    # A saturated basal-layer pulse directly exercises nonzero finite basal export.
    basal=[{**initial[0],"enthalpy_j_m2":8*LF},{**initial[1],"enthalpy_j_m2":20*LF}]
    for k in (0.,1e-5,1e-4,1e-3):
        for dt in (300,120,60):
            layers=basal;runoff=[];inter=[]
            for _ in range(10800//dt):
                layers,flow,drain=hydraulic(layers,dt,ksat=k)
                runoff.append(drain);inter.append(math.fsum(flow[:-1]))
            mass,energy=totals(layers);m0,e0=totals(basal);r=math.fsum(runoff)
            mr=mass-m0+r;er=energy-e0+LF*r
            if abs(mr)>1e-8 or abs(er)>1e-5 or (k>0 and r<=0) or (k==0 and r!=0):raise ArithmeticError("basal pulse closure")
            rows.append({"kind":"SYNTHETIC_HYDRAULIC_BASAL_PULSE","ksat_m_s":k,"dt":dt,"elapsed_seconds":10800,"status":"COMPLETE",
                         "runoff_kg_m2":r,"internal_percolation_kg_m2":math.fsum(inter),"mass_residual":mr,"energy_residual":er})
    return rows

def run():
    rad=source();native=source_receipt();nodes={}
    for key,v in native["provenance"]["target_nodes"].items():
        a,b=(v["atmospheric_endpoints"][str(h)] for h in (3,6))
        p=next(w for w in bounds(v["precipitation_cumulative_mm_and_error"])["joint_witnesses"] if w["name"]=="min_snow")["intervals"][1]
        nodes[key]=(a,b,p)
    sites=[]
    for s in rad["rows"]:
        cells={x["cell_id"]:x for x in s["cells"]}
        scenario=next(x for x in s["scenarios"] if (x["fraction"],x["surrounding_albedo"],x["surrounding_c"],x["horizon_method"])==(.5,.8,-10.,"linear"))
        cases={}
        for mode in MODES:
            rows=[]
            for x in scenario["fields"]:
                c=cells[x["cell_id"]];a,b,p=nodes["%.2f:%.2f"%tuple(c["native_node"])]
                rows.append({"cell_id":x["cell_id"],**simulate(x["area_m2"],c["slope_deg"],x["incoming_sw_w_m2_bounds"][0],x["incoming_lw_w_m2"],a,b,p["snow_mm"],p["non_snow_mm"] if mode==MODES[1] else 0.)})
            done=[x for x in rows if x["status"]=="COMPLETE"]
            cases[mode]={"complete":len(done),"attempted":len(rows),"status_counts":{k:sum(x["status"]==k for x in rows) for k in sorted({x["status"] for x in rows})},
                "coverage_pct":100*math.fsum(x["area_m2"] for x in done)/s["domain_area_m2"],
                "max_abs_mass_residual_kg":max(abs(x["mass_residual_kg"]) for x in rows),
                "max_abs_energy_residual_j":max(abs(x["energy_residual_j"]) for x in rows),
                "runoff_kg_complete":math.fsum(x["terms_slope_m2"]["runoff"]*x["facet_area_m2"] for x in done),"fields":rows}
        sites.append({"site":s["site"],"scenarios":cases})
    return {"schema":"geo-obs-h11-hydraulic-skin/0.1","rows":sites,"stress":stress(),"operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Synthetic initial state, original Dec18 IFS only; not GFS cross-cycle forcing.",
        "Finite-rate gravity-only Ksat sensitivity, effective saturation cubed, residual 5% mass, receiving air volume limit, no capillary gradient/preferential flow.",
        "Explicit zero-storage skin against old top layer; subfreezing solid surface or wet 0C, excess energy enters enthalpy once. No independent skin layer storage.",
        "Phase geometry/thermal stability rejection before committing step; no ponding or full melt, no calibrated parameters."]}

def self_test():
    l=[{"mass_kg_m2":30.,"depth_m":.15,"conductivity_w_m_k":.2,"enthalpy_j_m2":10*LF},
       {"mass_kg_m2":60.,"depth_m":.3,"conductivity_w_m_k":.3,"enthalpy_j_m2":-60*CI*5}]
    a,flow,r=hydraulic(l,60,ksat=1e-3)
    assert flow[0]>0 and r==0 and diagnose(a[1])["temperature_c"]>-5
    b,f,r=hydraulic(l,60,ksat=0)
    assert b==l and f==[0,0] and r==0
    wet_bottom=[l[0],{**l[1],"enthalpy_j_m2":20*LF}]
    _,f,r=hydraulic(wet_bottom,60,ksat=1e-3)
    assert f[0]>0 and r>0
    three=[l[0],l[1],l[1]]
    _,f,r=hydraulic(three,60,ksat=1e-3)
    assert f[0]>0 and f[1]==0 and r==0
    dry=[{**l[0],"enthalpy_j_m2":-30*CI*5}]
    met={"air_c":-5.,"dewpoint_c":-6.,"pressure_hpa":800.,"wind_ms":2.}
    s=skin(dry,met,0.,250.,60)
    assert s is not None and s["skin_c"]<0 and abs(s["balance_residual_w_m2"])<1e-7
    s=skin(dry,met,1000.,400.,60)
    assert s["skin_c"]==0 and s["melt_energy_w_m2"]>0
    assert step(dry,met,0.,250.,0.,0.,60)["status"]=="COMPLETE"

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run();d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    for x in d["rows"]:print("H11",x["site"],{k:{a:b for a,b in v.items() if a!="fields"} for k,v in x["scenarios"].items()})
    print("Stress",[{k:v for k,v in x.items() if k!="final_layers"} for x in d["stress"]])
if __name__=="__main__":main()
