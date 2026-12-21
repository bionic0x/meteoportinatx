#!/usr/bin/env python3
"""WFJ frozen state/SSA/albedo sensitivity, not a calibrated forecast or runoff score."""
import argparse
import collections
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from alp_surface_energy import CI, LF
from geo_obs_h11_hydraulic_skin import step, skin
from geo_obs_h11_mass_exchange import totals
from geo_obs_h11_stratified_ssa import route
from geo_obs_spatial_operator import canonical, sha
from geo_obs_wfj_positive import source, observations, forcing, albedo, metric, utc, LOCAL, STEP, NEEDED

PILOT_ARTIFACT=17339531818
PILOT_ZIP="2a88deceab1972b126a21dee332c9a6add7bd3f86c6b5cac67dcf79c1b8d3d25"
PILOT_RECEIPT="2a0c1a1e4ef0f4a62598c704fcb79d29c33dd7826c407555d1d7375863a68a52"
FIRST_RECEIPT="414223da17ee52de715bb78b2eb72790445b1f77e66f41fc0c668d03d2d20bba"
CASES={
    "LEGACY_DRY":(False,False,"FIXED"),
    "SSA_DRY":(False,True,"FIXED"),
    "LEGACY_WET":(True,False,"FIXED"),
    "SSA_WET":(True,True,"FIXED"),
    "ALBEDO_PERSIST_DRY":(False,False,"PERSIST"),
    "ALBEDO_DYNAMIC_DRY":(False,False,"DYNAMIC"),
    "SSA_WET_DYNAMIC":(True,True,"DYNAMIC"),
}
PHASES=(1.,.5,0.)
SUSPECT_YEARS={1997,2000,2005}


def pinned(archive=None):
    raw=Path(archive).read_bytes() if archive else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{PILOT_ARTIFACT}/zip"],
        capture_output=True,check=True,timeout=90).stdout
    if len(raw)!=141863 or sha(raw)!=PILOT_ZIP:
        raise ValueError("pilot ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):
            raise ValueError("pilot ZIP CRC/duplicates")
        for name,pin in (("geo-obs-wfj-positive-conditional.json",FIRST_RECEIPT),
                         ("geo-obs-wfj-positive-snow-conditional.json",PILOT_RECEIPT)):
            d=json.loads(z.read(name))
            h=d.pop("sha256_receipt")
            if h!=pin or sha(canonical(d))!=pin:
                raise ValueError("pilot receipt")
    if len(d["selected_windows"])!=35 or any(d[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
        raise ValueError("pilot scope")
    return d


def local_label(value):
    t=datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError("UTC label required")
    return t.astimezone(LOCAL).replace(tzinfo=None)


def initial_layers(h,mass,wet):
    if not .1<=h<=5 or not 50*h<=mass<=600*h:
        raise ValueError("initial geometry")
    # Same total mass and geometry as cold legacy; hypothetical 3% volumetric water at 0 C.
    out=[]
    for f,k in ((.25,.2),(.75,.3)):
        water=1000*h*f*.03 if wet else 0.
        if water>=mass*f:
            raise ValueError("initial water domain")
        out.append({"mass_kg_m2":mass*f,"depth_m":h*f,"conductivity_w_m_k":k,
                    "enthalpy_j_m2":water*LF if wet else -mass*f*CI*5})
    return out


def stratified(layers,dt,*,cos_slope):
    # Fixed SSA hypotheses, not observed WFJ_MOD profiles or inferred grain evolution.
    q=route(layers,(50.,10.),dt,cos_slope=cos_slope)
    return q["layers"],q["flows_kg_m2"],q["runoff_kg_m2"]


def age_alpha(alpha,dt,snow,skin_c):
    # Predeclared sensitivity only; no fit to WFJ outcomes.
    tau=(1. if skin_c>=-.1 else 5.)*86400
    aged=.45+(alpha-.45)*math.exp(-dt/tau)
    return aged+(.90-aged)*(-math.expm1(-snow/2.))


def prior_alpha(rows,i):
    for j in range(i,max(-1,i-49),-1):
        t,v=rows[j]
        if rows[i][0]-t>timedelta(hours=24):
            break
        if v.get("HS") is None or v["HS"]<.1:
            continue
        a=albedo(v)
        if a is not None:
            return a,utc(t)
    return None,None


def valid(v):
    return all(v.get(k) is not None and math.isfinite(v[k]) for k in NEEDED if k!="HS") and (
        223.15<=v["TA"]<=313.15 and 0<v["RH"]<=1 and 0<=v["VW"]<=80
        and 0<=v["ISWR"]<=1600 and 0<=v["ILWR"]<=1600 and v["PSUM"]>=0)


def replay(w,alt,phase,case,a0,mass=None):
    wet,use_ssa,mode=CASES[case]
    h=w[0][1].get("HS")
    if h is None or not .1<=h<=5:
        return {"status":"INITIAL_HS_UNSUPPORTED","points":[]}
    if mode!="FIXED" and a0 is None:
        return {"status":"NO_PRIOR_DAYLIGHT_ALBEDO","points":[]}
    if len(w)<2 or any(b[0]-a[0]!=STEP for a,b in zip(w,w[1:])):
        return {"status":"NONCONTIGUOUS","points":[]}
    if not all(valid(v) for _,v in w):
        return {"status":"FORCING_REJECTED","points":[]}
    try:
        layers=initial_layers(h,300*h if mass is None else mass,wet)
    except ValueError:
        return {"status":"INITIAL_GEOMETRY_REJECTED","points":[]}
    m0,e0=totals(layers)
    alpha=.8 if mode=="FIXED" else a0
    flow=[];external=[];mass_flux=[];points=[]
    status="COMPLETE"
    for (_,a),(end,b) in zip(w,w[1:]):
        fa,fb=forcing(a,alt),forcing(b,alt)
        rr=[]
        for s in range(0,1800,60):
            f=(s+30)/1800
            met={k:fa[k]+(fb[k]-fa[k])*f for k in fa}
            sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
            lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
            p=b["PSUM"]/30
            q=step(layers,met,sw,lw,p*phase,p*(1-phase),60,
                   absorptivity=.2 if mode=="FIXED" else 1-alpha,
                   routing=stratified if use_ssa else None)
            if q["status"]!="COMPLETE":
                status=q["status"]
                break
            layers=q["layers"]
            rr.append(q["runoff"])
            flow.append(q["runoff"])
            external.append(q["external_j_m2"])
            mass_flux.append(q["snow"]+q["rain"]+q["vapor"]-q["runoff"])
            if mode=="DYNAMIC":
                alpha=age_alpha(alpha,60,p*phase,q["skin"]["skin_c"])
        if status!="COMPLETE":
            break
        sk=skin(layers,fb,b["ISWR"],b["ILWR"],60,absorptivity=.2 if mode=="FIXED" else 1-alpha)
        ot=b.get("TSS")
        obs_t=ot-273.15 if ot is not None and 223.15<=ot<=278.15 else None
        points.append({"utc":utc(end),"skin_c":sk["skin_c"] if sk else None,
                       "obs_skin_c":obs_t,"alpha":alpha,"obs_alpha":albedo(b),
                       "runoff_interval_mm":math.fsum(rr),"lysi_label_unscored":b.get("LYSI"),
                       "swe_mm":totals(layers)[0]})
    mf,ef=totals(layers)
    mr=mf-m0-math.fsum(mass_flux)
    er=ef-e0-math.fsum(external)
    if abs(mr)>1e-8 or abs(er)>1e-5:
        raise ArithmeticError("trajectory conservation")
    return {"status":status,"points":points,"completed_intervals":len(points),
            "initial_mass_mm":m0,"final_mass_mm":mf if status=="COMPLETE" else None,
            "runoff_mm_conditional":math.fsum(flow) if status=="COMPLETE" else None,
            "mass_residual":mr,"energy_residual":er}


def block_audit(pilot):
    rows=collections.defaultdict(list)
    by_regime=collections.defaultdict(list)
    for w in pilot["selected_windows"]:
        c=next(x for x in w["replay"]["scenarios"] if x["phase_snow_fraction"]==1.)
        for p in c["points"]:
            v=p["surface_c"]
            if all(v[k] is not None for k in ("obs","h11","h10","persistence")):
                e=[(v[k]-v["obs"])**2 for k in ("h11","h10","persistence")]
                rows[w["hydrological_year_end"]].append(e)
                by_regime[w["calendar_regime"]].append(e)
    a=np.array([[len(x),*np.sum(x,axis=0)] for x in rows.values()])
    rng=np.random.default_rng(501)
    b=a[rng.integers(len(a),size=(10000,len(a)))].sum(axis=1)
    rm=np.sqrt(b[:,1:]/b[:,0,None])
    return {"years":len(a),"common_labels":int(a[:,0].sum()),"seed":501,"resamples":10000,
            "rmse_h11_minus_h10_quantiles":np.quantile(rm[:,0]-rm[:,1],[.025,.5,.975]).tolist(),
            "rmse_h11_minus_persistence_quantiles":np.quantile(rm[:,0]-rm[:,2],[.025,.5,.975]).tolist(),
            "by_regime":{k:{"n":len(v),"rmse_h11_h10_persistence":np.sqrt(np.mean(v,axis=0)).tolist()} for k,v in by_regime.items()},
            "scope":"descriptive clustered bootstrap, not prospective inference"}


def common_scores(windows):
    out={}
    for phase in PHASES:
        for case in CASES:
            for target,model,obs,old in (("TSS","skin_c","obs_skin_c","surface_c"),("ALBEDO","alpha","obs_alpha","albedo")):
                pairs=[]
                nwin=0
                available=0
                for w in windows:
                    base=w["cases"][str(phase)]["LEGACY_DRY"]
                    exp=w["cases"][str(phase)][case]
                    bp={x["utc"]:x for x in base["points"]}
                    previous=w["legacy"][str(phase)]
                    pv={x["utc"]:x[old]["persistence"] for x in previous}
                    if target=="ALBEDO":
                        pv={x["utc"]:w["prior_alpha"] for x in exp["points"]}
                    hits=[]
                    for x in exp["points"]:
                        t=x["utc"];q=bp.get(t)
                        if x[model] is not None and x[obs] is not None:
                            available+=1
                        if q is None or any(v is None for v in (x[model],x[obs],q[model],pv.get(t))):
                            continue
                        hits.append((x[model],q[model],pv[t],x[obs]))
                    pairs.extend(hits);nwin+=bool(hits)
                out[f"{phase}:{case}:{target}"]={"planned":6*len(windows),"available":available,"common":len(pairs),
                    "common_windows":nwin,"experiment":metric([(x[0],x[3]) for x in pairs]),
                    "legacy":metric([(x[1],x[3]) for x in pairs]),"persistence":metric([(x[2],x[3]) for x in pairs])}
    return out


def swe_pairs(rows,alt):
    ids=[i for i,(_,v) in enumerate(rows) if v.get("SWE_M") is not None]
    out=[]
    for i,j in zip(ids,ids[1:]):
        a,b=rows[i],rows[j]
        hours=(b[0]-a[0]).total_seconds()/3600
        if not 0<hours<=72:
            continue
        w=rows[i:j+1]
        q={"start_utc_nominal":utc(a[0]),"end_utc_nominal":utc(b[0]),"hours":hours,
           "start_swe_mm":a[1]["SWE_M"],"end_swe_mm":b[1]["SWE_M"],"status":"UNKNOWN",
           "persistence_difference_nominal_mm":a[1]["SWE_M"]-b[1]["SWE_M"]}
        if any(v.get("HS") is None or not .1<=v["HS"]<=5 for _,v in w):
            q["status"]="HS_SUPPORT_REJECTED"
        elif not all(valid(v) for _,v in w):
            q["status"]="FORCING_REJECTED"
        else:
            q["scenarios"]={}
            for f in PHASES:
                x=replay(w,alt,f,"LEGACY_DRY",None,mass=a[1]["SWE_M"])
                q["scenarios"][str(f)]={k:v for k,v in x.items() if k!="points"}
                q["scenarios"][str(f)]["nominal_difference_mm"]=None if x.get("final_mass_mm") is None else x["final_mass_mm"]-b[1]["SWE_M"]
            q["status"]="CONDITIONAL_NOMINAL_ONLY"
        out.append(q)
    return out


def run(raw,pilot):
    head,_,rows=observations(raw)
    alt=float(head["altitude"].split(";")[0])
    idx={t:i for i,(t,_) in enumerate(rows)}
    windows=[]
    for w in pilot["selected_windows"]:
        i=idx[local_label(w["window_start_utc"])]
        seq=rows[i:i+7]
        if utc(seq[-1][0])!=w["window_end_utc"]:
            raise ValueError("frozen window support")
        a0,at=prior_alpha(rows,i)
        q={"year":w["hydrological_year_end"],"regime":w["calendar_regime"],
           "lysimeter_qc":"SUSPECT_SEASON" if w["hydrological_year_end"] in SUSPECT_YEARS else "NO_SEASON_FLAG_NOT_CERTIFIED",
           "start_utc":w["window_start_utc"],"prior_alpha":a0,"prior_alpha_utc":at,"cases":{},
           "legacy":{str(x["phase_snow_fraction"]):x["points"] for x in w["replay"]["scenarios"]}}
        for f in PHASES:
            q["cases"][str(f)]={}
            for case in CASES:
                q["cases"][str(f)][case]=replay(seq,alt,f,case,a0)
            baseline=q["cases"][str(f)]["LEGACY_DRY"]
            old=next(x for x in w["replay"]["scenarios"] if x["phase_snow_fraction"]==f)
            if baseline["status"]!=old["h11_status"] or len(baseline["points"])!=len(old["points"]):
                raise ValueError("frozen baseline domain differs")
            for x,y in zip(baseline["points"],old["points"]):
                if x["utc"]!=y["utc"] or x["skin_c"]!=y["surface_c"]["h11"]:
                    raise ValueError("frozen skin baseline differs")
            if baseline["runoff_mm_conditional"]!=old["h11_runoff_conditional_mm"]:
                # fsum grouping differs only if a future frozen trajectory has multiple drainage intervals.
                if abs(baseline["runoff_mm_conditional"]-old["h11_runoff_conditional_mm"])>1e-12:
                    raise ValueError("frozen runoff baseline differs")
        windows.append(q)
    return {"schema":"geo-obs-wfj-state-ssa-albedo-shadow/0.1","source_sha256":sha(raw),
            "pilot_archive_sha256":PILOT_ZIP,"pilot_receipt_sha256":PILOT_RECEIPT,
            "support":"10-min lysimeter aggregated in 30-min bins from local midnight per Wever et al. 2014 DOI 10.5194/tc-8-257-2014, exact SMET label edge and footprint UNKNOWN; no runoff scoring",
            "state_sensitivity":"cold dry -5 C versus wet 0 C, 3% volumetric liquid, same total mass and geometry",
            "ssa_sensitivity":"fixed top 50 / basal 10 m2/kg, no observed SSA or evolution",
            "albedo_sensitivity":"last eligible daylight observation at or before initialization <=24h; 0.45 asymptote, 1/5-day wet/cold decay, fresh 0.90, 2 mm snow reset scale; not fitted",
            "windows":windows,"common_scores":common_scores(windows),"cluster_audit":block_audit(pilot),
            "swe_nominal_pairs":swe_pairs(rows,alt),"operational":False,"physical_validation":False,"ledger_eligible":False}


def self_test():
    assert age_alpha(.8,60,0.,0.)<.8
    assert age_alpha(.8,60,3.,0.)>.8
    assert totals(initial_layers(1.,300.,False))[0]==totals(initial_layers(1.,300.,True))[0]
    assert initial_layers(1.,300.,True)[0]["enthalpy_j_m2"]>0
    t=datetime(2016,1,1)
    r=[(t,{"HS":1.,"ISWR":100.,"OSWR":80.}),(t+STEP,{"HS":1.,"ISWR":0.,"OSWR":0.}),
       (t+2*STEP,{"HS":1.,"ISWR":100.,"OSWR":50.})]
    assert prior_alpha(r,1)==(.8,utc(t))
    assert prior_alpha(r,0)==(.8,utc(t))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path)
    p.add_argument("--archive")
    p.add_argument("--pilot")
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        self_test()
        return
    if not a.out:
        p.error("--out required")
    d=run(source(a.archive),pinned(a.pilot))
    d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:
        json.dump(d,f,allow_nan=False)
        f.write("\n")
    for f in PHASES:
        for c in CASES:
            rr=[w["cases"][str(f)][c] for w in d["windows"]]
            print("WFJ sensitivity",f,c,"complete",sum(x["status"]=="COMPLETE" for x in rr),
                  "positive",sum((x.get("runoff_mm_conditional") or 0)>0 for x in rr),
                  "sum_conditional_mm",math.fsum(x.get("runoff_mm_conditional") or 0 for x in rr),
                  "skin",d["common_scores"][f"{f}:{c}:TSS"],"albedo",d["common_scores"][f"{f}:{c}:ALBEDO"])
    print("WFJ cluster audit",d["cluster_audit"])
    print("WFJ SWE nominal",d["swe_nominal_pairs"])
    print("WFJ shadow receipt",d["sha256_receipt"])


if __name__=="__main__":
    main()
