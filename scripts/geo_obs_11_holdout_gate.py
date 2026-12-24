"""Frozen real native holdout receipt; no private data distributed."""
import argparse
import json
from pathlib import Path
import subprocess
from geo_obs_08_evidence_audit import inspect_zip, sha
from geo_obs_alpha_gate import evaluate
from geo_obs_spatial_operator import canonical

PIN=(17334000752,3190,"e149488b5e95feeb0d674a7dcda2b3ab7e5b4e996f2491e639108cb27c3d58eb","morphology-holdout.json",False)

def audit(raw,e):
    _,r,z=inspect_zip(raw,PIN)
    h=e["evidence_refs"]["morphology_holdout"]
    if z["receipt_sha256"]!=h["receipt_sha256"] or r["status"]!="REAL_NATIVE_HOLDOUT" or r["physical_validation"] is not False or r["openEO_processing_jobs"]!=0:
        raise ValueError("holdout scope or receipt")
    if len(r["cases"])!=3 or [x["case"] for x in r["cases"]]!=["T31TCH_07","T31TDG_07","T31TDG_15"]:
        raise ValueError("frozen case identity")
    pooled={k:dict(tp=0,fp=0,fn=0,tn=0) for k in ("none","cross","square")}
    for row in r["cases"]:
        if row["status"]!="REAL_NATIVE_HOLDOUT" or row["diagnostic"]["common_valid_cells"]!=2500 or len(row["assets"])!=4 or not all(a["readback_verified"] is True for a in row["assets"].values()):
            raise ValueError("native support or archive")
        for threshold in (1,50,80,100):
            for method in pooled:
                m=row["diagnostic"]["results"][f"{threshold}_{method}"]
                if sum(m[k] for k in pooled[method])!=2500:
                    raise ValueError("confusion closure")
                if threshold==80:
                    for k in pooled[method]:pooled[method][k]+=m[k]
    if any(v!=h[k] for k,v in pooled.items()) or h["cells"]!=7500 or h["physical_validation"] is not False:
        raise ValueError("pooled matrix or scope")
    decision=evaluate(e)
    if decision["status"]!="NO_GO" or len(decision["advertised_stream_blockers"])!=9 or decision["owner_approval"]:
        raise ValueError("unexpected widening")
    return {"schema":"geo-obs-11-holdout-gate/1","original_receipt_verified":True,"public_receipt":z,
        "private_raw_replay_assertion_only":True,"private_raw_replay_sha256":h["independent_replay_receipt_sha256"],
        "pooled":pooled,"physical_validation":False,"ledger_eligible":False,"decision":decision}

def main():
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{PIN[0]}/zip"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=30).stdout
    r=audit(raw,json.loads(a.evidence.read_bytes()));r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print("Original holdout receipt verified; 7500 cells; alpha NO_GO")
if __name__=="__main__":main()
