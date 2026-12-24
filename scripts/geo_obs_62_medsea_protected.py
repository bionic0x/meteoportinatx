#!/usr/bin/env python3
"""Independent protected MEDSEA current/profile pilot. No public raw data."""
import argparse
import contextlib
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile
from archive_store import GDriveStore
from cmems_toolbox_guard import require_toolbox
from geo_obs_59_marine_context import contract, current, profile, selftest
from geo_obs_cmems_protected import canon, sha, seal
from geo_obs_marine_phy_wav_probe import dry_gate

ART=17371153128
ZIP="0850c42ca47eaeb6e00cc4f0274b5725dff40603f19f7a53ba32bd91e9825716"
PIN="a3ae4f19bb48ab33183e42d6cad33e7d87542f180c6e436cba52976ef9320145"
SOURCE=17314376413
PREFIX="geo/runs/cmems-medsea-profile-diagnostic-20261218"
DEPTH_RUN_ART=17393153884
DEPTH_RUN_ZIP="1c0f6409792deff276dcd205ceedc819e4c62caea5dc04d7bae1f69d47dfb901"
DEPTH_RUN_RECEIPT="f8addea665bab3ababe4678ded38e9f89d5f2e4da4dc6fdbf9bc0e04192ea236"
PRIOR_ART=17372338062
PRIOR_ZIP="dd985f98211c2109c91ddcae5bf2af714d57873a633d9bca87dcd7010f3e34fb"
PRIOR_RECEIPT="bc09cf6a6596cf11557b46b2e5d59ec243ec4d3600901f3060bdb8a6a551546e"
TERMS_PREFIX="geo/runs/cmems-licence"
TERMS_RUNNER_PREFIX="geo/runs/cmems-licence-runner-20261221"
TERMS_EXPECTED="69346e13c1bc78f3083cfaa9f7527bd73f61297ae2042608c78020e763643899"
TERMS_BYTES=383015
TERMS_URL="https://marine.copernicus.eu/user-corner/service-commitments-and-licence"
MAX_ESTIMATED_MB=64
MAX_FILE=8*1024*1024

def source():
    def download(id):
        return subprocess.check_output(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{id}/zip"],timeout=30)
    raw=download(ART)
    assert len(raw)==1246 and sha(raw)==ZIP
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["medsea-contract.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==PIN==sha(canon(d))
    assert canon(d)==canon(contract(download(SOURCE)))
    return d

def verify_previous():
    raw=subprocess.check_output(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{PRIOR_ART}/zip"],timeout=30)
    assert len(raw)==860 and sha(raw)==PRIOR_ZIP
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["medsea-protected-status.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==PRIOR_RECEIPT==sha(canon(d))
    assert d["authentication"]=="VERIFIED" and d["archive_preflight"]=="VERIFIED"
    assert d["terms_status"]=="TERMS_PIN_MISSING"
    assert d["streams"]["current"]["status"]=="DRY_RUN_VERIFIED_TERMS_HOLD"
    assert d["streams"]["profile"]["error_type"]=="CoordinatesOutOfDatasetBounds"
    assert not any("subset" in x for x in d["streams"].values())
    return d

def verify_depth_attempt():
    raw=subprocess.check_output(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{DEPTH_RUN_ART}/zip"],timeout=30)
    assert len(raw)==959 and sha(raw)==DEPTH_RUN_ZIP
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["medsea-protected-status.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==DEPTH_RUN_RECEIPT==sha(canon(d))
    assert d["authentication"]=="VERIFIED" and d["archive_preflight"]=="VERIFIED"
    assert d["terms_status"]=="TERMS_RESTORE_FAILED"
    assert d["streams"]["current"]["status"]=="DRY_RUN_VERIFIED_TERMS_HOLD"
    assert d["streams"]["profile"]["error_type"]=="ValueError"
    assert d["streams"]["profile"]["requested_native_depth_m"]==[1.0182366371154785,97.92872619628906]
    assert not any("subset" in x for x in d["streams"].values())
    return d

def depth_bounds(spec):
    depth=spec["depth_m"]
    if len(depth)!=24 or depth!=sorted(set(depth)) or depth[0]!=1.0182366371154785 or depth[-1]!=97.92872619628906:
        raise ValueError("different pinned native depth centres")
    # Request precisely the 24 catalogue centres, not the out-of-bounds 0m.
    return {"minimum_depth":depth[0],"maximum_depth":depth[-1]}

def archive(store,name,raw):
    h=sha(raw); rel=f"{PREFIX}/{h}-{name}"
    store.put(rel,raw)
    stat=store.stat(rel)
    assert stat["sha256"]==h and stat["size"]==len(raw) and store.get(rel)==raw
    return {"path":rel,"sha256":h,"bytes":len(raw),"readback_verified":True}

def terms(store,expected):
    # Both locations refer to the SAME reviewed private PDF. The second is
    # a distinct app-created archive path for the owner's existing drive.file OAuth client.
    if expected!=TERMS_EXPECTED or not re.fullmatch(r"[a-f0-9]{64}",expected or ""):
        return None,"TERMS_PIN_MISSING_OR_DIFFERENT",[]
    checks=[]
    for prefix in (TERMS_PREFIX,TERMS_RUNNER_PREFIX):
        rel=f"{prefix}/{expected}-terms"
        check={"archive_path":rel}
        checks.append(check)
        try:
            meta=store.stat(rel)
            if meta is None:
                check["status"]="NOT_VISIBLE_OR_MISSING"
                continue
            if meta.get("sha256")!=expected or meta.get("size")!=TERMS_BYTES:
                check["status"]="METADATA_MISMATCH"
                return None,"TERMS_INTEGRITY_HOLD",checks
            check["metadata_verified"]=True
            raw=store.get(rel)
            if len(raw)!=TERMS_BYTES or sha(raw)!=expected:
                check["status"]="BYTE_MISMATCH"
                return None,"TERMS_INTEGRITY_HOLD",checks
            check["status"]="BYTE_READBACK_VERIFIED"
            return expected,"PINNED_REVIEWED_BYTES_VERIFIED",checks
        except Exception as e:
            check["status"]="ARCHIVE_ACCESS_OR_READ_ERROR"
            check["error_type"]=type(e).__name__
    return None,"TERMS_RESTORE_FAILED",checks

def dry_summary(response,variables):
    status=getattr(response.status,"value",response.status)
    def size(v):
        return v if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0 else None
    return {"status":status if status in ("000","001") else "OTHER",
            "exact_variables":set(response.variables or [])==set(variables),
            "estimated_file_mb":size(response.file_size),
            "estimated_transfer_mb":size(response.data_transfer_size)}

def diagnostic_selftest():
    from types import SimpleNamespace
    class Missing:
        def stat(self,rel):return None
    class Mismatch:
        def stat(self,rel):return {"sha256":"0"*64,"size":TERMS_BYTES}
    assert terms(Missing(),TERMS_EXPECTED)[1]=="TERMS_RESTORE_FAILED"
    assert terms(Mismatch(),TERMS_EXPECTED)[1]=="TERMS_INTEGRITY_HOLD"
    assert terms(Missing(),"0"*64)[1]=="TERMS_PIN_MISSING_OR_DIFFERENT"
    r=SimpleNamespace(status="001",variables=["thetao"],file_size=1.,data_transfer_size=65.)
    assert dry_summary(r,["thetao"])["estimated_transfer_mb"]==65.
    try:dry_gate(r,["thetao"])
    except ValueError as e:assert str(e)=="estimated size cap"
    else:raise AssertionError("transfer cap relaxed")

def run():
    report={"schema":"geo-obs62-medsea-protected/1","contract_sha256":PIN,"status":"PARTIAL_OR_BLOCKED","authentication":"NOT_TESTED","archive_preflight":"NOT_TESTED","terms_status":"NOT_VERIFIED","streams":{},"physical_validation":False,"ledger_eligible":False,"operational":False,"public_redistribution":False,"forecast_initialization_utc":None}
    user=os.getenv("COPERNICUSMARINE_SERVICE_USERNAME");pw=os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
    if not user or not pw:report["authentication"]="MISSING";return report
    logging.disable(logging.CRITICAL)
    with open(os.devnull,"w") as sink,contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
        try:
            d=source()
            verify_previous()
            verify_depth_attempt()
            report["depth_recovery_failed_receipt_sha256"]=DEPTH_RUN_RECEIPT
            report["previous_failed_receipt_sha256"]=PRIOR_RECEIPT
            report["acquisition_client"]=require_toolbox()
            import copernicusmarine as cm
            import xarray as xr
            if cm.login(username=user,password=pw,check_credentials_valid=True) is not True:
                report["authentication"]="REJECTED";return report
            report["authentication"]="VERIFIED"
            if os.getenv("ARCHIVE_ENABLED")!="activo":raise PermissionError("archive disabled")
            store=GDriveStore();q=store.quota()
            if q is None or (q.get("libre_bytes") is not None and q["libre_bytes"]<32*1024*1024):raise ValueError("archive quota")
            report["archive_preflight"]="VERIFIED"
            term,report["terms_status"],report["terms_checks"]=terms(store,os.getenv("MEDSEA_TERMS_SHA256"))
            budget=MAX_ESTIMATED_MB
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                for key in ("current","profile"):
                    s=d["streams"][key];row={"dataset":s["dataset"],"version":s["version"],"status":"UNKNOWN"}
                    report["streams"][key]=row
                    try:
                        kw=dict(dataset_id=s["dataset"],dataset_version=s["version"],dataset_part=s["part"],username=user,password=pw,variables=s["variables"],minimum_longitude=d["bbox"][0],minimum_latitude=d["bbox"][1],maximum_longitude=d["bbox"][2],maximum_latitude=d["bbox"][3],start_datetime=d["start"],end_datetime=d["end"],coordinates_selection_method="strict-inside",output_directory=root,output_filename=key+".nc",file_format="netcdf",disable_progress_bar=True,overwrite=False)
                        if key=="profile":
                            kw.update(depth_bounds(s))
                            row["requested_native_depth_m"]=[kw["minimum_depth"],kw["maximum_depth"]]
                        row["stage"]="PROVIDER_DRY_RUN"
                        response=cm.subset(**kw,dry_run=True)
                        row["stage"]="DRY_RESPONSE_CONTRACT"
                        row["dry_response_summary"]=dry_summary(response,s["variables"])
                        try:estimate=dry_gate(response,s["variables"])
                        except ValueError as e:
                            row["dry_gate_reason"]={
                                "dry run did not confirm exact variable request":"STATUS_OR_VARIABLES_MISMATCH",
                                "unavailable size estimate":"ESTIMATE_UNAVAILABLE",
                                "estimated size cap":"ESTIMATED_SIZE_CAP"
                            }.get(str(e),"UNCLASSIFIED_CONTRACT_FAILURE")
                            raise
                        row["stage"]="AGGREGATE_ESTIMATED_CAP"
                        if estimate["estimated_transfer_mb"]>budget:raise ValueError("aggregate estimated transfer cap")
                        budget-=estimate["estimated_transfer_mb"]
                        # No raw response serialization: only documented nonsensitive fields.
                        row["dry_run"]=estimate
                        row["status"]="DRY_RUN_VERIFIED"
                        if term is None:
                            row["status"]="DRY_RUN_VERIFIED_TERMS_HOLD";continue
                        row["stage"]="PROVIDER_ACQUISITION"
                        response=cm.subset(**kw)
                        if getattr(response.status,"value",response.status)!="000":raise ValueError("subset status")
                        f=root/(key+".nc")
                        if not f.is_file() or f.is_symlink() or not 0<f.stat().st_size<=MAX_FILE:raise ValueError("file cap")
                        row["stage"]="SUBSET_ARCHIVE_READBACK"
                        row["subset"]=archive(store,key+".nc",f.read_bytes())
                        row["stage"]="DECODED_SUPPORT_CONTRACT"
                        with xr.open_dataset(f) as ds:
                            detail=current(ds,s) if key=="current" else profile(ds,s)
                        rec=seal({"schema":"geo-obs62-medsea-private-diagnostic/1","contract_sha256":PIN,"dataset":s["dataset"],"version":s["version"],"part":s["part"],"terms_sha256":term,"terms_source":TERMS_URL,"permission_reference":"Owner requested private MEDSEA acquisition in sprint #501; protected environment approval required","subset":row["subset"],"diagnostic":detail,"source_file_hash_available":False,"physical_validation":False,"ledger_eligible":False,"operational":False})
                        row["receipt"]=archive(store,key+"-receipt.json",canon(rec))
                        row["status"]="PRIVATE_SUBSET_RESTORED" if detail["status"]=="DIAGNOSTIC_READ" else "PRIVATE_SUBSET_SUPPORT_HOLD"
                        row["stage"]="COMPLETE"
                    except Exception as e:
                        row["error_type"]=type(e).__name__
                if all(x["status"]=="PRIVATE_SUBSET_RESTORED" for x in report["streams"].values()) and len(report["streams"])==2:
                    report["status"]="REAL_MEDSEA_PRIVATE_READBACK"
                elif len(report["streams"])==2 and all(x["status"]=="DRY_RUN_VERIFIED_TERMS_HOLD" for x in report["streams"].values()):
                    report["status"]="DRY_RUNS_VERIFIED_TERMS_HOLD"
                report["private_attempt_receipt"]=archive(store,"attempt.json",canon(seal(report)))
        except Exception as e:
            report["error_type"]=type(e).__name__
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        require_toolbox();d=source();selftest(d);verify_previous();verify_depth_attempt();diagnostic_selftest()
        assert depth_bounds(d["streams"]["profile"])=={"minimum_depth":1.0182366371154785,"maximum_depth":97.92872619628906}
        try:depth_bounds({**d["streams"]["profile"],"depth_m":[0.]+d["streams"]["profile"]["depth_m"][1:]})
        except ValueError:pass
        else:raise AssertionError("out-of-bounds depth admitted")
    else:
        if not a.out:p.error("--out required")
        d=seal(run())
        with a.out.open("xb") as f:f.write(canon(d))
        print("MEDSEA "+d["status"])
        raise SystemExit(0 if d["status"]=="REAL_MEDSEA_PRIVATE_READBACK" else 2)
