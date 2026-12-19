"""Verify the frozen public transport receipt and cross-check scoped alpha claims."""
import argparse
import json
from pathlib import Path
import subprocess
from geo_obs_08_evidence_audit import inspect_zip,sha
from geo_obs_alpha_gate import evaluate
from geo_obs_spatial_operator import canonical

PIN=(17331307659,1772,"a6ebbdc785738cc67f83f2ef26cf1ed74c5b38f1f5f20579815245efe9e5eb76","indexed-toa.json",True)

def audit(raw,evidence):
    content,r,z=inspect_zip(raw,PIN)
    e=evidence["evidence_refs"]["toa_indexed"]
    if sha(content)!=e["receipt_bytes_sha256"] or z["receipt_sha256"]!=e["receipt_sha256"]:
        raise ValueError("receipt mismatch")
    if r["status"]!="NATIVE_TOA_INDEXED_WINDOWS_VERIFIED" or r["source_tile_verified"] is not True or r["physical_validation"] is not False or r["openEO_processing_jobs"]!=0:
        raise ValueError("transport or scope mismatch")
    if r["special_values"]!={"NODATA":0,"SATURATED":32767} or r["radiometry"]["quantification"]!=10000 or r["radiometry"]["offsets"]!={"B03":-1000,"B11":-1000}:
        raise ValueError("radiometric XML contract")
    for band,count in (("B03",400),("B11",100)):
        a=r["assets"][band]
        if a["status"]!="INDEXED_WINDOW_READ" or a["valid_cells"]!=count or e["native_valid_cells"][band]!=count or a["full_asset_sha256"] is not None or a["archive"]["readback_verified"] is not True:
            raise ValueError("native window or archive mismatch")
    m=evidence["evidence_refs"]["morphology"];restore=evidence["evidence_refs"]["drive_restore"]
    if m["cells"]!=100 or m["square_80"]!={"tp":34,"fp":0,"fn":0,"tn":66} or m["independent_tiles"]!=0 or m["physical_validation"] is not False or restore["recurring_restore_verified"] is not False:
        raise ValueError("pilot scope or recurrence overclaim")
    decision=evaluate(evidence)
    if decision["status"]!="NO_GO" or len(decision["advertised_stream_blockers"])!=9 or decision["owner_approval"]:
        raise ValueError("unexpected widening of release")
    return {"schema":"geo-obs-10-alpha-transport-audit/1","public_transport_receipt":z,
        "public_transport_receipt_verified":True,"private_raw_replay_assertion_only":True,
        "private_raw_replay_sha256":e["independent_replay_receipt_sha256"],
        "private_restore_assertion_only":True,"recurring_restore_verified":False,
        "physical_validation":False,"ledger_eligible":False,"alpha_decision":decision}

def main():
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{PIN[0]}/zip"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=30).stdout
    r=audit(raw,json.loads(a.evidence.read_bytes()));r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print("Frozen native TOA transport receipt verified; private replay pinned, alpha NO_GO")
if __name__=="__main__":main()
