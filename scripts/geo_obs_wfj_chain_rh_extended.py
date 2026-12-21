#!/usr/bin/env python3
"""Resume the exact admitted #616 checkpoint under a single-label RH sensitivity.
No widened global QC limit, no provider refetch or data assimilation."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime,timedelta
from pathlib import Path
import geo_obs_wfj_continuous_memory as m
import geo_obs_wfj_memory_depletion_phase as q
import geo_obs_wfj_spring_preferential as p
import geo_obs_wfj_sno_initializer as s
from geo_obs_spatial_operator import canonical,sha

ART=17368548471
ZIP="6b3f2dd367214cbbb05a273120630b6f341a3d45bd4ba0076d65fc6f8bcd0a42"
PIN="9eeee141666a54a63a7e455dc7dda233b6e501178f118fbb0929679201fa92ae"
LABEL=datetime(2017,4,5,17,30)
START=datetime(2017,4,5,8,30)
TARGETS=(1.,.999)

def prior(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=89186 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        obj=json.loads(z.read("wfj-depletion-chain-shadow.json"))
    digest=obj.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(obj))!=PIN:raise ValueError("receipt identity")
    return obj

def copy_one(seq,target):
    if target not in TARGETS:raise ValueError("RH sensitivity")
    out=[];audit=[]
    for t,v in seq:
        new=dict(v)
        if t==LABEL:
            if v["RH"]!=1.003 or v["PSUM"]!=0:raise ValueError("frozen RH label")
            new["RH"]=target;audit.append({"utc":s.utc(t),"raw_rh":v["RH"],"hypothetical_rh":target,"raw_psum_mm":v["PSUM"]})
        out.append((t,new))
    if len(audit)!=1:raise ValueError("exact label required")
    return out,audit

def run(old,profiles,raw,targets=TARGETS):
    if tuple(targets) not in (TARGETS,(1.,),(.999,)):raise ValueError('unsupported target subset')
    if old["source_sha256"]!=sha(raw):raise ValueError("source mismatch")
    _,_,rows=s.observations(raw);seq,original_audit=m.forcing(rows,m.START,q.END,1.)
    state=next(x for x in profiles["profiles"] if x["date"]=="20170328")["states"][0]
    original=old["result"]["runs"]
    if len(original)!=5 or any(x["status"]!="COMPLETE" for x in original[:4]) or original[-1]["status"]!="FORCING_REJECTED":
        raise ValueError("frozen chain support")
    checkpoint=original[3]["checkpoint"];bad=original[-1]
    if checkpoint["utc"]!=s.utc(START) or bad["rejection"]["right"]!=LABEL.isoformat():raise ValueError("frozen resume time")
    schedule,audit=q.phase_schedule(seq,.5,.5)
    if audit!=old["result"]["phase_audit"]:raise ValueError("frozen phase schedule")
    result=[]
    for target in targets:
        shadow,changed=copy_one(seq,target)
        new_schedule,new_audit=q.phase_schedule(shadow,.5,.5)
        if new_schedule!=schedule or new_audit!=audit:raise ArithmeticError("phase schedule changed")
        runs=[];start=START;cp=checkpoint
        while start<q.END:
            end=min(start+timedelta(days=2),q.END)
            y=q.execute(m.bracket(shadow,start,end),start,end,state["layers"],"RH_"+str(target)+"_"+start.isoformat(),
                ice_limit=.01,schedule=schedule,checkpoint=cp)
            if not runs:
                if y["points"][:len(bad["points"])]!=bad["points"]:raise ArithmeticError("accepted prefix changed")
            runs.append(y)
            if y["checkpoint"] is None:break
            cp=y["checkpoint"];start=end
        all_runs=[*original[:4],*runs]
        elapsed=math.fsum(x["elapsed_seconds"] for x in all_runs)
        drainage=math.fsum(sum(x["runoff_mm_by_domain"]) for x in all_runs)
        precip=math.fsum(x["precipitation_applied_mm"] for x in all_runs)
        mr=all_runs[-1]["final_mass_mm"]-all_runs[0]["initial_mass_mm"]-math.fsum(x["vapor_exchange_mm"] for x in all_runs)-precip+drainage
        er=all_runs[-1]["final_energy_j_m2"]-all_runs[0]["initial_energy_j_m2"]-math.fsum(x["external_energy_j_m2"] for x in all_runs)
        if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("chain ledger closure")
        result.append({"target":target,"changed":changed,"runs":runs,"exact_prior_points":len(bad["points"]),
            "complete_to_april8":start==q.END,"elapsed_seconds":elapsed,"runoff_mm":drainage,"precipitation_applied_mm":precip,
            "mass_residual":mr,"energy_residual":er})
    return {"schema":"geo-obs-wfj-chain-single-rh-sensitivity/0.1","source_sha256":sha(raw),"previous_receipt":PIN,
        "resume_checkpoint_sha256":checkpoint["sha256_state"],"unchanged_phase_schedule_sha256":sha(canonical(schedule)),
        "prior_forcing_audit":original_audit,"result":result,
        "limitations":["One explicit retrospective RH1.003 label, two hypothetical values, no widened global QC gate and no instrument calibration.",
            "All 4 preceding checkpoints frozen, accepted fifth segment prefix exact, no later profile assimilation; full phase schedule unchanged.",
            "No certified LYSI timing or phase skill. No operational acceptance."],"operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    v={"RH":1.003,"PSUM":0.};seq=[(LABEL,v)]
    out,a=copy_one(seq,1.)
    assert out[0][1]["RH"]==1. and v["RH"]==1.003 and len(a)==1

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path);a.add_argument("--previous");a.add_argument("--spring")
    a.add_argument("--archive");a.add_argument("--target",type=float,choices=TARGETS);a.add_argument("--self-test",action="store_true");args=a.parse_args()
    if args.self_test:self_test();return
    if not args.out:a.error("--out required")
    out=run(prior(args.previous),p.frozen(args.spring),s.source(args.archive),TARGETS if args.target is None else (args.target,))
    if args.target is not None:
        out["schema"]="geo-obs-wfj-chain-single-rh-sensitivity-part/0.1"
        out["target_subset"]=[args.target]
        out["paired_comparison_complete"]=False
    out["sha256_receipt"]=sha(canonical(out))
    with args.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ RH continuation",[{k:v for k,v in x.items() if k!="runs"} for x in out["result"]])
    print("WFJ RH continuation receipt",out["sha256_receipt"])
if __name__=="__main__":main()
