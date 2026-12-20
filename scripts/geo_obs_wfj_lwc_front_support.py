#!/usr/bin/env python3
"""March WFJ cold-content/LWC hypotheses and radar support audit.
No liquid inserted at subfreezing equilibrium. No fitted radar threshold."""
import argparse
import csv
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_dual_domain_cfl as c
import geo_obs_wfj_dual_domain_march as d
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_march_radiation_instruments as r
from alp_h11_layer_enthalpy import diagnose, geometry, WATER_DENSITY
from alp_surface_energy import LF
from geo_obs_h11_mass_exchange import totals
from geo_obs_spatial_operator import canonical,sha

ART=17362426136
ZIP="27fc9be12aa684ecfc7c5102aa2d1b13a05eb432c54733099d86bf7900311335"
PIN="e9d5ee7a78ae343c2d53acc6602e5109bbc05856918fc5d40ca9c8a21aa66d71"
THRESHOLDS=(.001,.005,.01,.02,.04)
TOP_LIMIT=.15
LWC=(0.,.005,.02,.04)
REFERENCE="Queno et al. 2020 doi:10.5194/tc-14-3449-2020 sections 2.1,3.1.2; Koch et al. 2019 doi:10.1029/2018WR024431 (24h GPS bulk retrieval)."

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=31847 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        obj=json.loads(z.read("wfj-march-radiation-instruments-shadow.json"))
    digest=obj.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(obj))!=PIN:raise ValueError("receipt identity")
    return obj

def alternative(layers,lwc):
    # Whole native cells ending at or above the fixed 15cm depth only.
    # Preserve total water mass and geometry; explicitly change enthalpy,
    # do not maintain the observed subfreezing temperature with liquid.
    depth=0.;out=[];changed=[];cold_cost=0.;latent_cost=0.
    for i,x in enumerate(layers):
        depth+=x["depth_m"];q=dict(x)
        if depth<=TOP_LIMIT+1e-10:
            old=diagnose(x)
            if old["liquid_kg_m2"]!=0 or old["temperature_c"]>=0:
                raise ValueError("not cold dry original")
            liquid=WATER_DENSITY*lwc*x["depth_m"]
            if liquid>=x["mass_kg_m2"]:raise ValueError("water mass")
            q["enthalpy_j_m2"]=LF*liquid
            got=diagnose(q)
            if abs(got["liquid_kg_m2"]-liquid)>1e-9 or got["temperature_c"]!=0:
                raise ArithmeticError("phase identity")
            cold_cost-=x["enthalpy_j_m2"];latent_cost+=LF*liquid
            changed.append({"cell":i,"bottom_depth_m":depth,"liquid_mm":liquid,
                "original_temperature_c":old["temperature_c"],"new_temperature_c":0.})
        out.append(q)
    if not changed:raise ValueError("no shallow native cells")
    geometry(out);m0,h0=totals(layers);m,h=totals(out)
    if abs(m-m0)>1e-9 or abs(h-h0-cold_cost-latent_cost)>1e-7:raise ArithmeticError("alternative closure")
    return out,{"lwc_vol":lwc,"bottom_warmed_m":changed[-1]["bottom_depth_m"],"cells":changed,
        "initial_liquid_mm":math.fsum(x["liquid_mm"] for x in changed),
        "warming_j_m2":cold_cost,"melting_j_m2":latent_cost,"added_initial_energy_j_m2":h-h0,
        "swe_mm":m,"status":"COUNTERFACTUAL_CONFLICTS_WITH_MANUAL_TEMPERATURES"}

def front(layers,threshold):
    # Retain exact original operator and add diagnostic thresholds.
    base=ORIGINAL_OPERATOR(layers,threshold)
    depth=0.;last={str(t):None for t in THRESHOLDS}
    wet=[];bulk=0.
    for x in layers:
        depth+=x["depth_m"];q=diagnose(x)
        theta=q["liquid_kg_m2"]/(WATER_DENSITY*x["depth_m"]);bulk+=q["liquid_kg_m2"]
        wet.append((depth,theta))
        for t in THRESHOLDS:
            if theta>=t:last[str(t)]=depth
    base["diagnostic"]={"bulk_liquid_mm":bulk,"max_cell_lwc_vol":max(v for _,v in wet),
        "thresholds":[{"lwc_vol":t,"surface_connected_height_m":ORIGINAL_OPERATOR(layers,t)["height_above_ground_m"],
        "deepest_wet_cell_bottom_height_m":None if last[str(t)] is None else depth-last[str(t)]} for t in THRESHOLDS]}
    return base

ORIGINAL_OPERATOR=d.operator

def replay(seq,start,layers,label):
    # Read-only diagnostic wrapper scoped to this call. Frozen integrator unchanged.
    old=d.operator;d.operator=front
    try:return e.replay(seq,start,layers,d.CASES["MATRIX_CONTROL"],label)
    finally:d.operator=old

def strip(points):
    out=[]
    for row in points:
        q=dict(row)
        for k in ("matrix_front","preferential_front_separate"):
            q[k]={a:b for a,b in q[k].items() if a!="diagnostic"}
        out.append(q)
    return out

def instrument_context(raw,files,archive,profile,runs):
    _,_,rows=s.observations(raw);idx=dict(rows)
    start=datetime.fromisoformat(profile["profile_label"]).astimezone(s.LOCAL).replace(tzinfo=None)
    end=start+timedelta(days=1)
    gpr=r.instrument_series(files,"data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt",1)
    points=[]
    maps=[{v["utc"]:v for v in x["points"]} for x in runs]
    for shift in (-60,0,60):
        pairs=[]
        for stamp,v in sorted(gpr.items()):
            t=stamp-timedelta(minutes=shift)
            if not start<=t<=end or t not in idx:continue
            val=v[0]/100;obs=idx[t];hs=obs["HS"]
            if hs is None or not math.isfinite(val):continue
            utc=s.utc(t)
            q={"raw_label":stamp.isoformat(),"nominal_model_utc":utc,"gpr_height_m":val,
                "automatic_hs_m":hs,"automatic_hs_minus_gpr_m":hs-val,
                "within_3cm_of_automatic_surface":abs(hs-val)<=.03,
                "obs_tss_c":None if obs["TSS"] is None else obs["TSS"]-273.15,
                "raw_lysi_mm":obs["LYSI"],"raw_psum_mm":obs["PSUM"],"model":{}}
            for run,m in zip(runs,maps):
                if utc in m:q["model"][run["policy"]]={"matrix_depth_m":m[utc]["domain_depth_m"][0],
                    **m[utc]["matrix_front"]["diagnostic"]}
            pairs.append(q)
        points.append({"candidate_clock_shift_minutes":shift,"matches":pairs,
            "near_surface_count":sum(x["within_3cm_of_automatic_surface"] for x in pairs),
            "interpretation":"3cm descriptive sensitivity, not radar resolution, neither reclassification nor time selection"})
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        txt=z.read("wfj-complementary-originals/gps/002-gps-derived_snow_properties.csv")
    gps=[q for q in csv.DictReader(io.StringIO(txt.decode("latin1")),delimiter=";")
         if q["Date (dd.mm.yyyy)"] in ("12.03.2017","13.03.2017","14.03.2017","15.03.2017","16.03.2017")]
    if len(gps)!=5:raise ValueError("GPS dates")
    return {"gpr_clock_candidates":points,"gps_nominal_daily":gps,
        "clock_certified":False,"footprint_certified":False,"radar_classification":"UNKNOWN",
        "gps_scope":"Bulk 24h retrieval, not local instantaneous LWC; zero does not establish zero in every stratum."}

def run(prior,profiles,raw,files,archive):
    profile=next(x for x in profiles["profiles"] if x["member"]==profiles["selected"])
    initial=profile["layers"]
    start=datetime.fromisoformat(profile["profile_label"]).astimezone(s.LOCAL).replace(tzinfo=None)
    end=start+timedelta(days=1)
    _,_,rows=s.observations(raw)
    seq=[(t,v) for t,v in rows if start-timedelta(minutes=15)<=t<=end+timedelta(minutes=15)]
    if len(seq)!=50 or any(v["PSUM"]!=0 for _,v in seq):raise ValueError("forcing support")
    shadow,_,_=r.night_possible(seq)
    runs=[replay(shadow,start,initial,"FROZEN_DRY")]
    old=next(x for x in prior["runs"] if x["policy"]=="PPL_NIGHT_MATRIX")
    if strip(runs[0]["points"])!=old["points"] or runs[0]["last_columns"]!=old["last_columns"]:
        raise ArithmeticError("dry replay changed")
    states=[{"status":"OBSERVED_COLD_CONDITIONAL_DRY","swe_mm":totals(initial)[0],"initial_liquid_mm":0.,
             "added_initial_energy_j_m2":0.}]
    for theta in LWC:
        q,a=alternative(initial,theta);states.append(a)
        runs.append(replay(shadow,start,q,"WARM_TOP_"+str(theta)))
    maps=[{v["utc"]:v for v in x["points"] if v["radiance_equivalent_skin_c"] is not None and v["observed_tss_c"] is not None} for x in runs]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    scores={x["policy"]:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for x,m in zip(runs,maps)}
    scores["PERSISTENCE_PRIOR_0930"]=s.metric([(seq[0][1]["TSS"]-273.15,maps[0][t]["observed_tss_c"]) for t in common])
    return {"schema":"geo-obs-wfj-lwc-front-support/0.1","previous_ppl_receipt":PIN,"source_sha256":sha(raw),
        "reference":REFERENCE,"profile_initial_min_temperature_c":min(diagnose(x)["temperature_c"] for x in initial),
        "profile_initial_max_temperature_c":max(diagnose(x)["temperature_c"] for x in initial),
        "initial_cold_content_j_m2":-totals(initial)[1],"states":states,"runs":runs,"common_labels":common,"tss_scores":scores,
        "instrument_context":instrument_context(raw,files,archive,profile,runs),
        "limitations":["Counterfactual initial liquid cases preserve SWE and geometry by replacing ice with liquid after warming shallow cells; added initial heat recorded; incompatible with observed cold CAAML temperatures, not calibrated initializers.",
        "Five fixed LWC threshold operators and deepest-cell diagnostics are not electromagnetic radar operators. Near-surface GPR may be ambiguous; no dry/surface reclassification or time shift selection.",
        "Matrix-control trajectories only, observed forcing and retrospective -4 W/m2 shadow; no hydraulic validation, real runoff score or production promotion."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.1,"mass_kg_m2":20.,"enthalpy_j_m2":-42000.,"conductivity_w_m_k":.1}
    q,a=alternative([x],.02)
    assert a["initial_liquid_mm"]==2. and a["added_initial_energy_j_m2"]==42000.+2*LF
    assert totals(q)[0]==20. and front(q,.02)["diagnostic"]["bulk_liquid_mm"]==2.
    assert x["enthalpy_j_m2"]==-42000.

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--previous");p.add_argument("--profile")
    p.add_argument("--archive");p.add_argument("--instruments");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    archive,files=s.original(a.instruments)
    out=run(frozen(a.previous),c.frozen(a.profile),s.source(a.archive),files,archive);out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ LWC states",out["states"])
    for q in out["runs"]:
        print("WFJ LWC replay",{k:v for k,v in q.items() if k not in ("points","last_columns","remesh_events")})
    print("WFJ LWC common",len(out["common_labels"]),out["tss_scores"])
    print("WFJ LWC GPR near-surface",[(x["candidate_clock_shift_minutes"],x["near_surface_count"],len(x["matches"])) for x in out["instrument_context"]["gpr_clock_candidates"]])
    print("WFJ LWC receipt",out["sha256_receipt"])
if __name__=="__main__":main()
