#!/usr/bin/env python3
"""Protected CMEMS E1b: separate login, bounded subset, private readback, public status only."""
import argparse
import contextlib
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile
import geo_obs_cmems_sst_probe as p
from archive_store import GDriveStore, LocalStore

PREFIX="geo/runs/cmems-sst-e1b-20261218"
def canon(d):
    return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(b):
    return hashlib.sha256(b).hexdigest()
def seal(d):
    assert "sha256_receipt" not in d
    return {**d,"sha256_receipt":sha(canon(d))}
def archive(store,filename,raw):
    digest=sha(raw)
    rel=f"{PREFIX}/{digest}-{filename}"
    store.put(rel,raw)
    meta=store.stat(rel)
    assert meta["sha256"]==digest and meta["size"]==len(raw)
    assert store.get(rel)==raw
    return {"path":rel,"sha256":digest,"bytes":len(raw),"readback_verified":True}
def public_report():
    return {"schema":"geo-obs-cmems-protected/1","source_probe_blob":"e3fcdd1fc85d0d3c98e3f9ba61340b6a66f6de0e","day":p.DAY,"version":p.VERSION,"bbox":p.BOX,"datasets":[p.SST,p.ANOM],"authentication":"NOT_TESTED","archive_preflight":"NOT_TESTED","gate":"NOT_PROVEN","assets":[],"private_receipt":None,"physical_validation":False,"ledger_eligible":False,"operational":False,"public_redistribution":False,"source_file_hash_available":False}
def execute():
    report=public_report()
    logging.disable(logging.CRITICAL)
    user=os.getenv("COPERNICUSMARINE_SERVICE_USERNAME")
    password=os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
    if not user or not password:
        report["authentication"]="MISSING_MARINE_CREDENTIALS"
        return report
    # No provider stdout, stderr, exception text or credential files in artifacts.
    with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            import copernicusmarine
            ok=copernicusmarine.login(username=user,password=password,check_credentials_valid=True)
            report["authentication"]="VERIFIED" if ok is True else "REJECTED_OR_NOT_VERIFIED"
        except Exception as e:
            report.update(authentication="ERROR",authentication_error_type=type(e).__name__)
        if report["authentication"]!="VERIFIED":
            return report
        if os.getenv("ARCHIVE_ENABLED")!="activo":
            report["archive_preflight"]="ARCHIVE_DISABLED"
            return report
        try:
            store=GDriveStore()
            q=store.quota()
            if q is None or (q.get("libre_bytes") is not None and q["libre_bytes"]<16*1024*1024):
                raise RuntimeError("archive quota unavailable or insufficient")
            report["archive_preflight"]="VERIFIED"
        except Exception as e:
            report.update(archive_preflight="BLOCKED",archive_error_type=type(e).__name__)
            return report
        try:
            with tempfile.TemporaryDirectory(prefix="cmems-private-") as tmp:
                out=Path(tmp)
                original=p.run(out)
                private=seal(original)
                report["subset_gate"]=original["gate"]
                if "error_type" in original:
                    report["subset_error_type"]=original["error_type"]
                for asset in original["assets"]:
                    name=asset["filename"]
                    assert name in ("sst.nc","anomaly.nc")
                    raw=(out/name).read_bytes()
                    assert 0<len(raw)<=p.MAX_FILE and len(raw)==asset["bytes"] and sha(raw)==asset["sha256_subset"]
                    a=archive(store,name,raw)
                    report["assets"].append({**a,"dataset_id":asset["dataset_id"],"sha256_source":None})
                report["private_receipt"]=archive(store,"receipt.json",canon(private))
                if original["gate"]=="DIAGNOSTIC_READ" and len(report["assets"])==2:
                    report["gate"]="REAL_AUTHENTICATED_SUBSETS_PRIVATE_READBACK"
                else:
                    report["gate"]="PARTIAL_OR_BLOCKED"
        except Exception as e:
            report.update(gate="ARCHIVE_OR_ACQUISITION_ERROR",error_type=type(e).__name__)
    return report
def selftest():
    p.self_test()
    with tempfile.TemporaryDirectory() as tmp:
        store=LocalStore(tmp)
        a=archive(store,"sst.nc",b"synthetic only")
        assert a["readback_verified"] and a["sha256"]==sha(b"synthetic only")
        assert archive(store,"sst.nc",b"synthetic only")==a
    d=public_report()
    assert d["gate"]=="NOT_PROVEN" and not d["physical_validation"] and not d["ledger_eligible"]
    assert seal(d)["sha256_receipt"]==sha(canon(d))
    print("Protected archive contract synthetic PASS")
if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--self-test",action="store_true")
    a.add_argument("--out",type=Path)
    args=a.parse_args()
    if args.self_test:
        selftest()
    else:
        if not args.out:
            a.error("--out required")
        d=seal(execute())
        with args.out.open("xb") as f:
            f.write(canon(d))
        print("CMEMS authentication="+d["authentication"]+" archive="+d["archive_preflight"]+" gate="+d["gate"])
        raise SystemExit(0 if d["gate"]=="REAL_AUTHENTICATED_SUBSETS_PRIVATE_READBACK" else 2)
