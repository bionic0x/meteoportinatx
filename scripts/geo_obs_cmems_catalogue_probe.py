#!/usr/bin/env python3
"""Public Copernicus Marine catalogue probe; does not download ocean fields."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import time

PRODUCTS={
 "SST_MED_PHY_L4_NRT_010_004":{
  "class":"satellite_derived","expected":["cmems_obs-sst_med_phy_nrt_l4-0.01deg_P1D-m","cmems_obs-sst_med_phy_nrt_l4-0.01deg-anomaly_P1D-m","cmems_obs-sst_med_phy_nrt_l4-0.063deg_P1D-m","cmems_obs-sst_med_phy_nrt_l4-0.063deg-anomaly_P1D-m"]},
 "MEDSEA_ANALYSISFORECAST_PHY_006_013":{
  "class":"model_analysis_or_forecast_unresolved","expected":["cmems_mod_med_phy-temp_anfc_4.2km-2D_PT1H-m","cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m","cmems_mod_med_phy-mld_anfc_4.2km-2D_PT1H-m","cmems_mod_med_phy-tem_anfc_4.2km_P1D-m"]},
}
# Candidate offshore context envelope, not a verified marine-only polygon.
AOI={"site":"portinatx","point_wgs84":[1.51803,39.11365],"bbox_wgs84":[1.25,38.95,1.80,39.40],
     "status":"PROVISIONAL_DISCOVERY_ENVELOPE","wet_mask":"NOT_APPLIED"}

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(b):
    return hashlib.sha256(b).hexdigest()
def audit(data,pid,expected):
    products=[p for p in data.get("products",[]) if p.get("product_id")==pid]
    if len(products)!=1:
        return {"status":"PRODUCT_ID_UNRESOLVED","datasets":[],"missing":expected}
    matches=products[0].get("datasets",[])
    counts={d:sum(x.get("dataset_id")==d for x in matches) for d in expected}
    missing=[d for d,n in counts.items() if n!=1]
    return {"status":"FOUND" if not missing else "PARTIAL","datasets":sorted({x["dataset_id"] for x in matches if x.get("dataset_id")}),
            "missing_or_ambiguous":missing}

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"geo-obs-cmems-catalogue/0.1","executed_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
            "aoi":AOI,"data_access":"NOT_TESTED","license_review":"PENDING_PRODUCT_TERMS",
            "products":{}}
    for pid,spec in PRODUCTS.items():
        row={"observation_class_candidate":spec["class"],"expected":spec["expected"],"status":"UNKNOWN"}
        report["products"][pid]=row
        t=time.monotonic()
        try:
            cmd=["copernicusmarine","describe","--product-id",pid,"--return-fields","all","--max-concurrent-requests","2","--disable-progress-bar","--raise-on-error"]
            result=subprocess.run(cmd,capture_output=True,timeout=100,check=False)
            row["returncode"]=result.returncode
            if result.returncode!=0:
                row["status"]="CLI_FAILED"
                continue
            raw=result.stdout
            if len(raw)>8*1024*1024:
                row["status"]="METADATA_CAP_EXCEEDED"
                continue
            data=json.loads(raw)
            row.update(audit(data,pid,spec["expected"]))
            filename=pid+".json"
            (out/filename).write_bytes(raw)
            row.update(metadata_file=filename,sha256_metadata=sha(raw),bytes=len(raw))
        except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired) as e:
            row.update(status="ERROR",error_type=type(e).__name__)
        finally:
            row["elapsed_ms"]=round((time.monotonic()-t)*1000)
    report["catalogue_gate"]="PASS" if all(r["status"]=="FOUND" for r in report["products"].values()) else "PARTIAL"
    report["sha256_receipt"]=sha(canonical(report))
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("catalogue="+report["catalogue_gate"]+" data=NOT_TESTED")
    return 0 if report["catalogue_gate"]=="PASS" else 2

def self_test():
    assert audit({"products":[{"product_id":"p","datasets":[{"dataset_id":"d"}]}]},"p",["d"])["status"]=="FOUND"
    assert audit({"products":[{"product_id":"p","datasets":[{"dataset_id":"d"},{"dataset_id":"d"}]}]},"p",["d"])["status"]=="PARTIAL"
    assert audit({"products":[]},"p",["d"])["status"]=="PRODUCT_ID_UNRESOLVED"
    print("CMEMS synthetic metadata checks passed")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:
        self_test()
    elif args.out:
        raise SystemExit(run(args.out))
    else:
        p.error("--out or --self-test required")
