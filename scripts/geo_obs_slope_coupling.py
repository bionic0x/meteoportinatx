#!/usr/bin/env python3
"""Conservative slope-normal H10/H11 radiative replay on a frozen budget."""
import argparse
import io
import json
import math
from pathlib import Path
import subprocess
import zipfile

from alp_surface_energy import Pack, CI, LF, SIGMA, step
from alp_h11_layer_enthalpy import advance, diagnose, geometry
from geo_obs_spatial_operator import canonical, sha

ARTIFACT=17330158989
ZIP_SHA="545ba9cd30331570ece35b669354c054b2b492a8510f72935d210ab10b05dd48"
RECEIPT_SHA="7be0b817573869e015947cfe5c7a96bab519c502d696ff1b1bdf046e770a49fd"
WINDOW=10800
SWE=120.
T0=-8.
ALBEDO=.8
EMISSIVITY=.99
FRACTIONS=(0.,.5,1.)


def source(path=None):
    raw=Path(path).read_bytes() if path is not None else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],
        check=True,capture_output=True,timeout=60).stdout
    if len(raw)!=1921740 or sha(raw)!=ZIP_SHA:
        raise ValueError("radiative original ZIP pin mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:
            raise ValueError("invalid original ZIP")
        d=json.loads(z.read("geo-obs-radiative-budget.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or sha(canonical(d))!=h or d["schema"]!="geo-obs-orographic-radiative-budget/0.1" or d["window_seconds"]!=WINDOW or any(d[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
        raise ValueError("original budget identity/scope")
    return d


def basis(area,slope):
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (area,slope)) or area<=0 or not 0<=slope<85:
        raise ValueError("unsupported local planar facet")
    c=math.cos(math.radians(slope))
    return c,area/c


def experiment(area,slope,sw,lw,expected_net):
    """State density per slope-normal area, flux per inclined area, explicit map-back."""
    c,aslope=basis(area,slope)
    m=SWE*c
    d=(SWE/300)*c  # conditional parallel faces; vertical thickness -> normal
    pack=Pack(m,0.,-m*CI*T0)
    layers=[{"mass_kg_m2":m*f,"depth_m":d*f,"conductivity_w_m_k":k,
             "enthalpy_j_m2":m*f*CI*T0} for f,k in ((.25,.2),(.75,.3))]
    q=(1-ALBEDO)*sw+EMISSIVITY*(lw-SIGMA*(T0+273.15)**4)
    if not math.isclose(q,expected_net,abs_tol=1e-8,rel_tol=0):
        raise ValueError("frozen radiative component mismatch")
    e0=m*CI*T0
    elapsed=0;reason="COMPLETE";max_m=max_e=0.
    while elapsed<WINDOW:
        _,_,limit=geometry(layers)
        dt=min(300,WINDOW-elapsed,math.floor(limit*.9) if limit is not None else 300)
        if dt<1:
            reason="TIMESTEP_LIMIT";break
        try:
            new,led=step(pack,sw=sw,lw=lw,surface_c=T0,albedo=ALBEDO,sensible=0.,latent=0.,
                         ground=0.,rain_heat=0.,vapor_kg=0.,dt=dt,emissivity=EMISSIVITY)
            row=advance(layers,surface_flux_w_m2=q,ground_flux_w_m2=0.,dt_seconds=dt)
        except ValueError:
            reason="OUTSIDE_SHARED_MODEL_DOMAIN";break
        if row["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM" or led["runoff_kg_m2"]>1e-12 or abs(led["unallocated_j_m2"])>1e-8:
            reason="OUTSIDE_SHARED_FIXED_MASS_DOMAIN";break
        if abs(led["net_j_m2"]-q*dt)>1e-6:
            raise ArithmeticError("boundary input mismatch")
        pack,layers=new,row["layers"];elapsed+=dt
        max_m=max(max_m,abs(led["mass_residual_kg_m2"]),abs(row["mass_residual_kg_m2"]))
        max_e=max(max_e,abs(led["energy_residual_j_m2"]),abs(row["energy_residual_j_m2"]))
    m10=pack.ice+pack.liquid;m11=math.fsum(x["mass_kg_m2"] for x in layers)
    e10=pack.liquid*LF-pack.cold;e11=math.fsum(x["enthalpy_j_m2"] for x in layers)
    m_err=max(abs(m10-m),abs(m11-m));e_err=max(abs(e10-e0-q*elapsed),abs(e11-e0-q*elapsed))
    m_ext=max(abs(m10*aslope-SWE*area),abs(m11*aslope-SWE*area))
    e_ext=max(abs((e10-e0)*aslope-q*elapsed*aslope),abs((e11-e0)*aslope-q*elapsed*aslope))
    if m_err>1e-8 or e_err>1e-5 or m_ext>max(1e-5,SWE*area*1e-12) or e_ext>max(.1,abs(e0*aslope)*1e-12):
        raise ArithmeticError("slope/planar extensive conservation failed")
    final={"h10":{"ice_horizontal_kg_m2":pack.ice/c,"liquid_horizontal_kg_m2":pack.liquid/c,
                  "enthalpy_horizontal_j_m2":e10/c,"bulk_c":-pack.cold/(pack.ice*CI)},
           "h11":{"layers_slope_normal":layers,"mass_horizontal_kg_m2":m11/c,"enthalpy_horizontal_j_m2":e11/c,
                  "liquid_horizontal_kg_m2":math.fsum(diagnose(x)["liquid_kg_m2"] for x in layers)/c,
                  "top_layer_c":diagnose(layers[0])["temperature_c"]}}
    return {"status":reason,"elapsed_seconds":elapsed,"planar_area_m2":area,"facet_area_m2":aslope,
            "cos_slope":c,"initial_mass_kg":SWE*area,"initial_enthalpy_j":e0*aslope,
            "radiative_flux_slope_w_m2":q,"radiative_flux_horizontal_equivalent_w_m2":q/c,
            "applied_energy_j":q*elapsed*aslope,
            "mass_residual_slope_kg_m2":m_err,"energy_residual_slope_j_m2":e_err,
            "mass_residual_kg":m_ext,"energy_residual_j":e_ext,
            "max_step_mass_residual_kg_m2":max_m,"max_step_energy_residual_j_m2":max_e,
            "final":final if elapsed==WINDOW and reason=="COMPLETE" else None}


def aggregate(rows,total):
    done=[r for r in rows if r["final"] is not None]
    a=math.fsum(x["planar_area_m2"] for x in done)
    def mean(engine,key):
        return math.fsum(x["planar_area_m2"]*x["final"][engine][key] for x in done)/a if a else None
    return {"complete_cells":len(done),"attempted_cells":len(rows),"complete_planar_area_m2":a,
            "coverage_pct_domain":100*a/total,"estimated_facet_area_m2":math.fsum(x["facet_area_m2"] for x in done),
            "initial_mass_kg":math.fsum(x["initial_mass_kg"] for x in done),
            "applied_energy_j":math.fsum(x["applied_energy_j"] for x in done),
            "max_mass_residual_kg":max((x["mass_residual_kg"] for x in done),default=None),
            "max_energy_residual_j":max((x["energy_residual_j"] for x in done),default=None),
            "max_energy_residual_slope_j_m2":max((x["energy_residual_slope_j_m2"] for x in done),default=None),
            "mean_h10_bulk_c":mean("h10","bulk_c"),"mean_h11_top_layer_c":mean("h11","top_layer_c"),
            "mean_h10_liquid_horizontal_kg_m2":mean("h10","liquid_horizontal_kg_m2"),
            "mean_h11_liquid_horizontal_kg_m2":mean("h11","liquid_horizontal_kg_m2"),
            "termination_counts":{k:sum(r["status"]==k for r in rows) for k in sorted({r["status"] for r in rows})}}


def run(archive=None):
    d=source(archive);out=[]
    for site in d["rows"]:
        cells={x["cell_id"]:x for x in site["cells"]}
        selected=[s for s in site["scenarios"] if s["fraction"] in FRACTIONS and
                  (s["surrounding_albedo"],s["surrounding_c"],s["horizon_method"])==(.8,-10.,"linear")]
        if len(selected)!=3:raise ValueError("scenario inventory")
        scenarios={}
        baseline=[]
        for x in selected[0]["fields"]:
            cell=cells[x["cell_id"]];key="%.2f:%.2f"%tuple(cell["native_node"])
            sw,lw=d["native_ghi_lw_w_m2"][key]
            baseline.append({"cell_id":x["cell_id"],**experiment(x["area_m2"],0.,sw,lw,x["native_horizontal_net_w_m2"])})
        scenarios["HORIZONTAL_CONTROL"]={"summary":aggregate(baseline,site["domain_area_m2"]),"fields":baseline}
        for s in selected:
            for i,label in enumerate(("LOWER","UPPER")):
                rows=[]
                for x in s["fields"]:
                    cell=cells[x["cell_id"]]
                    if not cell["native_full_support"] or cell["area_m2"]!=x["area_m2"]:
                        raise ValueError("support mismatch")
                    rows.append({"cell_id":x["cell_id"],**experiment(x["area_m2"],cell["slope_deg"],
                                  x["incoming_sw_w_m2_bounds"][i],x["incoming_lw_w_m2"],x["net_radiation_w_m2_bounds"][i])})
                key=f"F{s['fraction']}_{label}"
                scenarios[key]={"summary":aggregate(rows,site["domain_area_m2"]),"fields":rows}
        out.append({"site":site["site"],"domain_area_m2":site["domain_area_m2"],"scenarios":scenarios})
    return {"schema":"geo-obs-slope-normal-coupling/0.1","source_receipt_sha256":RECEIPT_SHA,
            "window_seconds":WINDOW,"is_synthetic_initial_state":True,"initial_swe_horizontal_kg_m2":SWE,
            "operational":False,"physical_validation":False,"ledger_eligible":False,"rows":out,
            "limitations":["Representative local facet area Ah/cos(beta), not surveyed slope area or subgrid roughness.",
            "Mass and enthalpy per slope area equal horizontal state times cos(beta); normal thickness equals vertical thickness times cos(beta).",
            "Frozen interval mean radiative flux only, no time disaggregation claim; prescribed -8 C surface proxy; no latent/sensible/precipitation/ground exchange.",
            "Conditional radiation scenarios are not true uncertainty bounds. H11 internal conduction uses normal thickness, no lateral transport.",
            "Fixed-mass domain rejects runoff or phase limits before committing step. No operational or observational initialization."]}


def self_test():
    c,a=basis(100.,60.)
    assert math.isclose(a,200.) and math.isclose(SWE*c*a,12000.)
    lw=SIGMA*(T0+273.15)**4
    flat=experiment(100.,0.,100.,lw,20.)
    sloped=experiment(100.,60.,100.,lw,20.)
    assert flat["status"]==sloped["status"]=="COMPLETE"
    assert math.isclose(sloped["applied_energy_j"],2*flat["applied_energy_j"])
    assert math.isclose(sloped["initial_mass_kg"],flat["initial_mass_kg"])
    assert sloped["energy_residual_j"]<.1
    try:basis(100.,90.)
    except ValueError:pass
    else:raise AssertionError("invalid slope admitted")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.out:p.error("--out required")
    r=run(a.archive);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,allow_nan=False);f.write("\n")
    for x in r["rows"]:
        print(x["site"],{k:v["summary"] for k,v in x["scenarios"].items()})
    return 0


if __name__=="__main__":
    raise SystemExit(main())
