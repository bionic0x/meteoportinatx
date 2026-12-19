"""Verify the frozen historical and public DSM original receipts, not private pixel replays."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

def sha(b):return hashlib.sha256(b).hexdigest()

def acquire(pin,name,ascii_mode):
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{pin['artifact']}/zip"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=30).stdout
    if len(raw)!=pin["zip_bytes"] or sha(raw)!=pin["zip_sha256"]:
        raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=[name] or z.testzip() is not None:
            raise ValueError("archive structure or CRC")
        doc=json.loads(z.read(name))
    h=doc.pop("sha256_receipt")
    if h!=pin["receipt_sha256"] or h!=sha(json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=ascii_mode,allow_nan=False).encode()):
        raise ValueError("receipt canonical identity")
    if doc["physical_validation"] is not False or doc["ledger_eligible"] is not False:
        raise ValueError("scientific scope")
    return doc

def audit(e):
    h=e["evidence_refs"]["historical_native"];d=e["evidence_refs"]["independent_dsm_join"]
    hist=acquire(h,"historical-baselines.json",False)
    if hist["status"]!="REAL_NATIVE_HISTORICAL" or hist["selection_sha256"]!=h["selection_sha256"] or hist["same_acquisition_cross_baseline"] is not False or hist["openEO_processing_jobs"]!=0:
        raise ValueError("historic scope")
    if [r["case"] for r in hist["cases"]]!=["PB0500","PB0510","PB0511"]:
        raise ValueError("historic selection")
    for r in hist["cases"]:
        expected=h["cases"][r["case"]];m=r["diagnostic"]["results"]["80_square"]
        if r["status"]!="REAL_NATIVE_HISTORICAL" or r["diagnostic"]["common_valid_cells"]!=2500 or any(m[k]!=v for k,v in expected.items()) or len(r["assets"])!=4 or not all(a["readback_verified"] is True for a in r["assets"].values()):
            raise ValueError("historic matrix/source")
    dem=acquire(d,"holdout-public-dsm.json",True)
    if dem["source_receipt_sha256"]!=e["evidence_refs"]["morphology_residual"]["source_receipt_sha256"] or dem["crs"]!="EPSG:32631" or dem["alpha_decision"]["status"]!="NO_GO":
        raise ValueError("DSM support")
    if [r["case"] for r in dem["cases"]]!=["T31TCH_07","T31TDG_07","T31TDG_15"]:
        raise ValueError("DSM cases")
    totals=Counter()
    for r in dem["cases"]:
        if r["shape"]!=[50,50] or any(len(a)!=2500 for a in r["fields"].values()) or Counter(r["fields"]["state_10km"])!={k:v for k,v in r["class_counts"]["10000"].items() if v}:
            raise ValueError("DSM field closure")
        totals.update(r["fields"]["state_10km"])
    joined=Counter()
    for k,v in d["case_states"].items():
        if sum(v.values())!=e["evidence_refs"]["morphology_holdout"]["square"][k]:
            raise ValueError("private join group count")
        joined.update(v)
    if joined!=totals or d["cells"]!=7500:
        raise ValueError("private join total closure")
    return {"schema":"geo-obs-13-receipt-audit/1","historical_public_receipt_verified":True,"dem_public_receipt_verified":True,"private_raw_replays_hash_assertion_only":True,"physical_validation":False,"ledger_eligible":False,"historical_matrices":h["cases"],"dem_state_totals":dict(totals),"alpha_status":"NO_GO"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=audit(json.loads(a.evidence.read_bytes()));r["sha256_receipt"]=sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print("Historical and public DSM originals verified; private join totals close; alpha NO_GO")
if __name__=="__main__":main()
