#!/usr/bin/env python3
"""Frozen conditional holdout protocol. Selection never uses modeled losses or target temperatures."""
import argparse
import collections
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np
from geo_obs_wfj_positive import source,observations,replay,utc,STEP,LOCAL
from geo_obs_wfj_state_sensitivity import valid
from geo_obs_spatial_operator import canonical,sha

PINS=((17355523518,"237236297a61492d7e497ac2f1c6b04e5373ecd2a8e7d4c7c07c27af5056a816",(
    ("geo-obs-wfj-positive-conditional.json","414223da17ee52de715bb78b2eb72790445b1f77e66f41fc0c668d03d2d20bba"),
    ("geo-obs-wfj-positive-snow-conditional.json","2a0c1a1e4ef0f4a62598c704fcb79d29c33dd7826c407555d1d7375863a68a52"))),
    (17355596852,"4e6765a95e26790f9efc99f5ad718757e080bd203b6943573dfc8fcca95b4acf",(
    ("wfj-state-ssa-albedo-shadow.json","f65521b2c0e3da92275828637b21dadb83e640a14ddf5559aced949513b6a2ee"),)))
FROZEN_MANIFEST_SHA="05e112a74591f972fdbe2fbcb19c0f31f1b17c14d011458dbb0be25bb349cb68"
YEARS=tuple(y for y in range(1998,2017) if y not in (2000,2005))
BUFFER=timedelta(days=7)
HOURS=3
PARAMETERS={"initializer":"conditional two layers, 300kg/m3 unless admissible same-label SWE_M; -5C, dry",
    "phase_scenarios":[1.,.5,0.],"primary_phase":1.,"albedo":.8,"time_step_s":60,
    "baseline_code":"geo_obs_wfj_positive.replay unchanged; not dual-domain production skill",
    "selection_seed":"WFJ-holdout-501-phase28-v1","primary_metric":"paired TSS RMSE",
    "cluster_bootstrap":{"seed":501,"replicates":10000,"unit":"hydrological_year"},
    "completeness_minimum":.9,"minimum_episodes":30,"minimum_years":10,
    "no_retuning":True,"runoff_skill_allowed":False,"phase_skill_allowed":False}

def local(t):
    return datetime.fromisoformat(t).astimezone(LOCAL).replace(tzinfo=None)

def exclusions(paths):
    out=[]
    for (aid,digest,receipts),path in zip(PINS,paths):
        raw=Path(path).read_bytes() if path else subprocess.run(
            ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{aid}/zip"],
            capture_output=True,check=True,timeout=120).stdout
        if sha(raw)!=digest:raise ValueError("archive identity")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("archive CRC")
            for name,pin in receipts:
                q=json.loads(z.read(name));h=q.pop("sha256_receipt")
                if h!=pin or sha(canonical(q))!=pin:raise ValueError("receipt identity")
                for w in q.get("selected_windows",[]):
                    out.append((local(w["window_start_utc"]),local(w["window_end_utc"]),pin))
                for w in q.get("swe_nominal_pairs",[]):
                    out.append((local(w["start_utc_nominal"]),local(w["end_utc_nominal"]),pin))
    out.append((datetime(2016,5,1,9),datetime(2016,5,1,12),"original WFJ replay START"))
    return sorted(set(out))

def select(raw,excluded):
    _,_,rows=observations(raw);pools=collections.defaultdict(list);counts=collections.Counter()
    # Do not use any TSS, OSWR, SWE outcome or model skill for choosing windows.
    # Only March-July, fixed six-hour start grid, native forcing and LYSI support.
    for i,(t,v) in enumerate(rows[:-6]):
        if t.year not in YEARS or not 3<=t.month<=7 or t.minute!=0 or t.hour%6:continue
        end=t+timedelta(hours=HOURS)
        if any(t<=b+BUFFER and end>=a-BUFFER for a,b,_ in excluded):
            counts["prior_buffer"]+=1;continue
        w=rows[i:i+7]
        if w[-1][0]!=end or any(b[0]-a[0]!=STEP for a,b in zip(w,w[1:])):
            counts["cadence"]+=1;continue
        if not all(q["HS"] is not None and .1<=q["HS"]<=5 and valid(q) for _,q in w):
            counts["forcing_or_HS"]+=1;continue
        l=[q["LYSI"] for _,q in w]
        if any(x is None or x<0 for x in l):counts["lysi_support"]+=1;continue
        if any(x>0 for x in l[1:]):kind="POSITIVE_LABEL"
        elif all(x==0 for x in l):kind="ZERO_LABEL"
        else:counts["initial_positive_only"]+=1;continue
        rank=sha((PARAMETERS["selection_seed"]+"|"+utc(t)).encode())
        pools[t.year,kind].append((rank,t,end))
    selected=[];inventory=[]
    for year in YEARS:
        chosen=[]
        for kind in ("POSITIVE_LABEL","ZERO_LABEL"):
            candidates=sorted(pools[year,kind])
            allowed=[(rank,t,end) for rank,t,end in candidates if all(t>b+BUFFER or end<a-BUFFER for a,b in chosen)]
            inventory.append({"year":year,"kind":kind,"eligible":len(candidates),"separated":len(allowed)})
            if allowed:
                rank,t,end=allowed[0];chosen.append((t,end))
                selected.append({"year":year,"kind":kind,"start_utc":utc(t),"end_utc":utc(end),"rank_sha256":rank})
    return {"schema":"geo-obs-wfj-holdout-manifest/0.1","source_sha256":sha(raw),
        "parameters":PARAMETERS,"parameter_sha256":sha(canonical(PARAMETERS)),
        "prior_exclusions":[{"start_utc":utc(a),"end_utc":utc(b),"origin":c} for a,b,c in excluded],
        "excluded_years":[1997,2000,2005,2017],"buffer_days":BUFFER.days,"candidate_counts":inventory,
        "rejection_counts":dict(counts),"windows":selected,
        "scope":"Window-level retrospective holdout from same station, conditional on observed forcing and label class; not external forecast validation or certified runoff interval.",
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def evaluate(raw,manifest):
    _,_,rows=observations(raw);idx={utc(t):i for i,(t,_) in enumerate(rows)};results=[]
    if manifest["source_sha256"]!=sha(raw) or manifest["parameter_sha256"]!=sha(canonical(PARAMETERS)) or manifest["parameters"]!=PARAMETERS:
        raise ValueError("frozen manifest identity")
    for w in manifest["windows"]:
        i=idx[w["start_utc"]];seq=rows[i:i+7]
        if utc(seq[-1][0])!=w["end_utc"]:raise ValueError("manifest support")
        q=replay(seq,2540.)
        results.append({**w,"replay":q})
    scores={}
    for phase in PARAMETERS["phase_scenarios"]:
        groups=collections.defaultdict(list);secondary=collections.defaultdict(list);full=0
        for w in results:
            q=next(x for x in w["replay"]["scenarios"] if x["phase_snow_fraction"]==phase)
            full+=q["h11_status"]=="COMPLETE" and len(q["points"])==6
            for point in q["points"]:
                for key,dest in (("surface_c",groups),("albedo",secondary)):
                    a=point[key]
                    if all(a[k] is not None and math.isfinite(a[k]) for k in ("obs","h11","h10","persistence")):
                        dest[w["year"]].append([a[k]-a["obs"] for k in ("h11","h10","persistence")])
        def summarize(g):
            if not g:return {"n":0,"status":"UNKNOWN"}
            a=np.asarray([[len(v),*np.sum(np.square(v),axis=0)] for _,v in sorted(g.items())])
            rm=np.sqrt(a[:,1:].sum(axis=0)/a[:,0].sum())
            rng=np.random.default_rng(501);b=a[rng.integers(len(a),size=(10000,len(a)))].sum(axis=1)
            boot=np.sqrt(b[:,1:]/b[:,0,None])
            return {"n":int(a[:,0].sum()),"years":len(a),"rmse":rm.tolist(),
                "rmse_h11_minus_h10_ci95":np.quantile(boot[:,0]-boot[:,1],[.025,.975]).tolist(),
                "rmse_h11_minus_persistence_ci95":np.quantile(boot[:,0]-boot[:,2],[.025,.975]).tolist()}
        scores[str(phase)]={"h11_complete_windows":full,"planned":len(results),"TSS":summarize(groups),"albedo":summarize(secondary)}
    return {"schema":"geo-obs-wfj-holdout-legacy-baseline/0.1","manifest_sha256":sha(canonical(manifest)),
        "results":results,"scores":scores,"promotion":"NO_GO",
        "scope":"Frozen legacy H11/H10/persistence reference only. New dual-domain candidates remain blind until convergence and parameters fixed. No runoff skill."}

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);a.add_argument("--source");a.add_argument("--pilot");a.add_argument("--shadow");a.add_argument("--manifest",type=Path)
    args=a.parse_args();raw=source(args.source)
    if args.manifest:
        obj=json.loads(args.manifest.read_bytes());pin=obj.pop("sha256_receipt")
        if pin!=FROZEN_MANIFEST_SHA or pin!=sha(canonical(obj)):raise ValueError("manifest hash")
        out=evaluate(raw,obj)
    else:out=select(raw,exclusions((args.pilot,args.shadow)))
    out["sha256_receipt"]=sha(canonical(out))
    with args.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ holdout",out.get("candidate_counts",out.get("scores")));print("WFJ holdout receipt",out["sha256_receipt"])
if __name__=="__main__":main()
