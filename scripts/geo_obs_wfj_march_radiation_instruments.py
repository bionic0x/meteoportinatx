#!/usr/bin/env python3
"""March negative shortwave physically-possible-limit sensitivity and instrument support.
Preserve all frozen -2 W/m2 and strict paths. No radiometer recalibration."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_nocturnal_shadow as n
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_dual_domain_cfl as c
from geo_obs_wfj_dual_domain_march import CASES
from geo_obs_spatial_operator import canonical,sha

ART=17361932469
ZIP="502d9f9f0ab1d64cae7454135da17def504a43635a26aedbb01a55bf42461aa0"
PIN="ab6d400d70903b5022f084cec91062def946e4dd6a6a4939775bd8a9a827ebf2"
LIMIT=-4.
SUN_LIMIT=-3.
REFERENCE="Meloni et al. 2024, doi:10.5194/essd-16-543-2024; BSRN physically possible lower limit -4 W/m2, extremely rare -2 W/m2; not a station-specific offset calibration."

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=16850 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        d=json.loads(z.read("wfj-march-energy-coupled-shadow.json"))
    digest=d.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(d))!=PIN:raise ValueError("receipt identity")
    return d

def night_possible(seq):
    previous,audit=n.night_copy(seq)
    result=[];extra=[]
    for (t,v),(_,p) in zip(seq,previous):
        q=dict(p)
        sw=v["ISWR"];osw=v["OSWR"]
        if sw is not None and sw<0 and q["ISWR"]<0:
            sun=n.sun(t)
            allowed=LIMIT<=sw<0 and osw is not None and LIMIT<=osw<=0 and sun<SUN_LIMIT
            if allowed:q["ISWR"]=0.
            extra.append({"utc":s.utc(t),"raw_iswr_w_m2":sw,"raw_oswr_w_m2":osw,
                "solar_centre_deg_approx":sun,"accepted":allowed})
        result.append((t,q))
    return result,audit,extra

def instrument_series(files,name,width):
    result={}
    for line in files[name].decode("utf-8-sig").splitlines()[1:]:
        a=line.split()
        if not a:continue
        if len(a)!=width+1:raise ValueError("instrument field count")
        t=datetime.strptime(a[0],"%Y-%m-%d-%H-%M")
        if t in result:raise ValueError("duplicate instrument label")
        result[t]=[float(x) for x in a[1:]]
    return result

def diagnostic(runs,initial,files):
    therm=instrument_series(files,"data/SnowTemperature/Tsnow_WFJ_20170301-20170415.txt",6)
    gpr=instrument_series(files,"data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt",1)
    maps=[{v["utc"]:v for v in x["points"]} for x in runs]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    initial_t=e.temperatures(initial)
    output=[]
    for shift in (-60,0,60):
        levels=[]
        def local(t):
            return datetime.fromisoformat(t).astimezone(s.LOCAL).replace(tzinfo=None)+timedelta(minutes=shift)
        for i,h in enumerate((.2,.4,.6,.8,1.),1):
            k=str(h)
            pairs=[(t,therm[local(t)][i]) for t in common if local(t) in therm
                and math.isfinite(therm[local(t)][i])
                and all(m[t]["matrix_internal_c_by_height_m"].get(k) is not None for m in maps)
                and initial_t[k] is not None]
            scores={q["policy"]:s.metric([(m[t]["matrix_internal_c_by_height_m"][k],v) for t,v in pairs]) for q,m in zip(runs,maps)}
            scores["INITIAL_PROFILE_PERSISTENCE"]=s.metric([(initial_t[k],v) for _,v in pairs])
            levels.append({"height_above_ground_m":h,"pairs":len(pairs),"scores":scores})
        front=[]
        for t in common:
            stamp=local(t)
            if stamp not in gpr or not math.isfinite(gpr[stamp][0]):continue
            front.append({"model_utc":t,"instrument_nominal_label":stamp.isoformat(),
                "raw_front_height_m":gpr[stamp][0]/100,
                "model_matrix_threshold_height_m":{q["policy"]:m[t]["matrix_front"]["height_above_ground_m"] for q,m in zip(runs,maps)}})
        output.append({"candidate_clock_shift_minutes":shift,"common_labels":len(common),"levels":levels,
            "T0_nominal_finite":sum(local(t) in therm and math.isfinite(therm[local(t)][0]) for t in common),
            "T0_status":"NO_SNOW_SOIL_INTERFACE_OPERATOR",
            "gpr_nominal_matches":front,"gpr_score":None})
    return {"clock_certified":False,"footprint_certified":False,"no_shift_selected":True,"candidates":output,
        "interpretation":"Nominal internal-temperature diagnostic on common endpoints, includes initial-profile persistence. GPR absence is not zero height and not scored; T0 soil-node mismatch unscored."}

def run(old,profiles,raw,files):
    p=next(x for x in profiles["profiles"] if x["member"]==profiles["selected"])
    start=datetime.fromisoformat(p["profile_label"]).astimezone(s.LOCAL).replace(tzinfo=None)
    end=start+timedelta(days=1);_,_,rows=s.observations(raw)
    seq=[(t,v) for t,v in rows if start-timedelta(minutes=15)<=t<=end+timedelta(minutes=15)]
    if len(seq)!=50 or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])) or any(v["PSUM"]!=0 for _,v in seq):
        raise ValueError("forcing support")
    shadow,audit,extra=night_possible(seq)
    result=[]
    soil=e.soil_spec(files)
    for label,case,boundary,prior in (
        ("PPL_NIGHT_MATRIX","MATRIX_CONTROL",None,"NIGHT_MATRIX"),
        ("PPL_NIGHT_PREFERENTIAL","PREFERENTIAL_ISOLATED",None,"NIGHT_PREFERENTIAL"),
        ("PPL_NIGHT_PREFERENTIAL_SOIL","PREFERENTIAL_ISOLATED",soil,"NIGHT_PREFERENTIAL_SOIL")):
        q=e.replay(shadow,start,p["layers"],CASES[case],label,boundary)
        prev=next(x for x in old["runs"] if x["policy"]==prior)
        oldpoints=prev["points"]
        if q["points"][:len(oldpoints)]!=oldpoints:raise ArithmeticError("frozen prefix changed")
        q["frozen_prefix_labels_exact"]=len(oldpoints)
        print("WFJ March PPL",{k:v for k,v in q.items() if k not in ("points","last_columns","remesh_events")},flush=True)
        result.append(q)
    maps=[{v["utc"]:v for v in q["points"] if v["radiance_equivalent_skin_c"] is not None and v["observed_tss_c"] is not None} for q in result]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    initial=seq[0][1]["TSS"]-273.15
    scores={q["policy"]:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for q,m in zip(result,maps)}
    scores["PERSISTENCE_PRIOR_0930"]=s.metric([(initial,maps[0][t]["observed_tss_c"]) for t in common])
    return {"schema":"geo-obs-wfj-march-radiation-instruments/0.1","previous_receipt":PIN,
        "source_sha256":sha(raw),"reference":REFERENCE,"extra_night_audit":extra,"frozen_night_audit":audit,
        "runs":result,"common_tss_labels":common,"tss_scores":scores,
        "frozen_instrument_diagnostic":diagnostic(old["runs"],p["layers"],files),
        "new_instrument_diagnostic":diagnostic(result,p["layers"],files),
        "limitations":["Alternative -4 W/m2 physically-possible-limit sensitivity, selected after prior failure but sourced externally. Both shortwave channels within limit and geometric sun below -3 degrees for additional labels only.",
        "No daytime offset correction, no station calibration or BSRN certification, raw and frozen -2 results unchanged.",
        "Initial CAAML dry LWC hypothesis not quantitative measurement. No radar reflectivity model, certified clock/footprint or runoff skill."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    t=datetime(2017,3,14,23)
    v={"ISWR":-2.58,"OSWR":-1.92}
    x,a,b=night_possible([(t,v),(t.replace(hour=12),v)])
    assert x[0][1]["ISWR"]==0 and x[1][1]["ISWR"]==-2.58 and v["ISWR"]==-2.58
    assert len(a)==2 and len(b)==2

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--previous")
    parser.add_argument("--profile");parser.add_argument("--archive");parser.add_argument("--instruments")
    parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out:parser.error("--out required")
    _,files=s.original(a.instruments)
    out=run(frozen(a.previous),c.frozen(a.profile),s.source(a.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ PPL extra",out["extra_night_audit"])
    print("WFJ PPL scores",len(out["common_tss_labels"]),out["tss_scores"])
    print("WFJ instrument nominal",out["frozen_instrument_diagnostic"])
    print("WFJ PPL receipt",out["sha256_receipt"])
if __name__=="__main__":main()
