#!/usr/bin/env python3
"""One-shot private profile continuation; restore currents, never download them again."""
import argparse
import contextlib
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

import geo_obs_62_medsea_protected as m
from geo_obs_cmems_protected import canon, sha, seal

ART = 17396257661
ZIP = "a144e1a231d94a051435dcd12be0af20fcd13df0004341263b98c67841b3c561"
RECEIPT = "ca7b8edffa02200ab847e729a2307efe95df3850ea7fcc6a28b5e7d278533ebf"
PREFIX = "geo/runs/cmems-medsea-profile-only-20261221"

def require(ok):
    if not ok:
        raise ValueError("pinned contract or integrity mismatch")

def unseal(raw):
    obj = json.loads(raw)
    digest = obj.pop("sha256_receipt")
    require(digest == sha(canon(obj)))
    return obj, digest

def previous(raw=None):
    if raw is None:
        raw = subprocess.check_output(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"], timeout=30)
    require(len(raw) == 1380 and sha(raw) == ZIP)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist() == ["medsea-protected-status.json"] and z.testzip() is None)
        d, digest = unseal(z.read(z.namelist()[0]))
    require(digest == RECEIPT and d["contract_sha256"] == m.PIN)
    require(d["authentication"] == d["archive_preflight"] == "VERIFIED")
    require(d["terms_status"] == "PINNED_REVIEWED_BYTES_VERIFIED")
    c,p = d["streams"]["current"],d["streams"]["profile"]
    require(c["status"] == "PRIVATE_SUBSET_RESTORED" and c["stage"] == "COMPLETE")
    require(p["stage"] == "AGGREGATE_ESTIMATED_CAP" and p["error_type"] == "ValueError" and "subset" not in p)
    require(p["dry_response_summary"]["exact_variables"] is True)
    a,b=c["dry_run"]["estimated_transfer_mb"],p["dry_response_summary"]["estimated_transfer_mb"]
    require(0 < a <= m.MAX_ESTIMATED_MB and 0 < b <= m.MAX_ESTIMATED_MB and a+b > m.MAX_ESTIMATED_MB)
    return d

def restore(store, ref, suffix, cap):
    digest,size=ref["sha256"],ref["bytes"]
    require(ref["readback_verified"] is True and isinstance(size,int) and 0<size<=cap)
    require(ref["path"] == f"{m.PREFIX}/{digest}-{suffix}")
    meta=store.stat(ref["path"])
    require(meta is not None and meta["sha256"] == digest and meta["size"] == size)
    raw=store.get(ref["path"])
    require(len(raw)==size and sha(raw)==digest)
    return raw

def archive(store,name,raw):
    digest=sha(raw)
    rel=f"{PREFIX}/{digest}-{name}"
    store.put(rel,raw)
    meta=store.stat(rel)
    require(meta["sha256"]==digest and meta["size"]==len(raw) and store.get(rel)==raw)
    return {"path":rel,"sha256":digest,"bytes":len(raw),"readback_verified":True}

def replay_current(store, d, spec, root, xr):
    att=d["private_attempt_receipt"]
    original={k:v for k,v in d.items() if k!="private_attempt_receipt"}
    require(restore(store,att,"attempt.json",1024*1024)==canon(seal(original)))
    row=d["streams"]["current"]
    raw=restore(store,row["subset"],"current.nc",m.MAX_FILE)
    rec,_=unseal(restore(store,row["receipt"],"current-receipt.json",1024*1024))
    require(rec["contract_sha256"]==m.PIN and rec["terms_sha256"]==m.TERMS_EXPECTED)
    require(rec["subset"]==row["subset"] and rec["dataset"]==spec["dataset"] and rec["version"]==spec["version"] and rec["part"]==spec["part"])
    path=root/"current.nc"
    path.write_bytes(raw)
    with xr.open_dataset(path) as ds:
        detail=m.current(ds,spec)
    require(detail["status"]=="DIAGNOSTIC_READ" and canon(detail)==canon(rec["diagnostic"]))
    return {"status":"PRIVATE_CURRENT_REPLAY_VERIFIED","subset":row["subset"],"receipt":row["receipt"],"provider_transfer_mb":0}

def run():
    report={"schema":"geo-obs70-medsea-profile-only/1","previous_receipt_sha256":RECEIPT,"contract_sha256":m.PIN,"status":"BLOCKED","stage":"PREVIOUS_RECEIPT","physical_validation":False,"ledger_eligible":False,"operational":False,"public_redistribution":False,"max_new_estimated_transfer_mb":m.MAX_ESTIMATED_MB,"max_file_bytes":m.MAX_FILE}
    logging.disable(logging.CRITICAL)
    with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            d=previous(); spec=m.source()
            m.verify_previous();m.verify_depth_attempt();m.require_toolbox()
            report["stage"]="AUTHENTICATION"
            user=os.getenv("COPERNICUSMARINE_SERVICE_USERNAME");pw=os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
            require(bool(user and pw))
            import copernicusmarine as cm
            import xarray as xr
            require(cm.login(username=user,password=pw,check_credentials_valid=True) is True)
            report["authentication"]="VERIFIED"
            report["stage"]="ARCHIVE_PREFLIGHT"
            require(os.getenv("ARCHIVE_ENABLED")=="activo")
            store=m.GDriveStore();q=store.quota()
            require(q is not None and (q.get("libre_bytes") is None or q["libre_bytes"]>=32*1024*1024))
            report["archive_preflight"]="VERIFIED"
            report["stage"]="TERMS"
            term,report["terms_status"],report["terms_checks"]=m.terms(store,os.getenv("MEDSEA_TERMS_SHA256"))
            require(term==m.TERMS_EXPECTED)
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                report["stage"]="CURRENT_PRIVATE_REPLAY"
                report["current"]=replay_current(store,d,spec["streams"]["current"],root,xr)
                s=spec["streams"]["profile"]
                kw=dict(dataset_id=s["dataset"],dataset_version=s["version"],dataset_part=s["part"],username=user,password=pw,variables=s["variables"],minimum_longitude=spec["bbox"][0],minimum_latitude=spec["bbox"][1],maximum_longitude=spec["bbox"][2],maximum_latitude=spec["bbox"][3],start_datetime=spec["start"],end_datetime=spec["end"],coordinates_selection_method="strict-inside",output_directory=root,output_filename="profile.nc",file_format="netcdf",disable_progress_bar=True,overwrite=False,**m.depth_bounds(s))
                report["stage"]="PROFILE_DRY_RUN"
                r=cm.subset(**kw,dry_run=True)
                report["dry_response_summary"]=m.dry_summary(r,s["variables"])
                estimate=m.dry_gate(r,s["variables"])
                report["stage"]="PROFILE_ESTIMATED_CAP"
                require(0<estimate["estimated_transfer_mb"]<=m.MAX_ESTIMATED_MB)
                require(0<estimate["estimated_file_mb"]*1024*1024<=m.MAX_FILE)
                report["dry_run"]=estimate
                report["stage"]="PROFILE_ACQUISITION"
                r=cm.subset(**kw)
                require(getattr(r.status,"value",r.status)=="000")
                f=root/"profile.nc"
                require(f.is_file() and not f.is_symlink() and 0<f.stat().st_size<=m.MAX_FILE)
                report["stage"]="PROFILE_DECODE"
                with xr.open_dataset(f) as ds:
                    detail=m.profile(ds,s)
                require(detail["status"]=="DIAGNOSTIC_READ")
                report["stage"]="PROFILE_ARCHIVE_READBACK"
                asset=archive(store,"profile.nc",f.read_bytes())
                rec=seal({"schema":"geo-obs70-profile-private/1","previous_receipt_sha256":RECEIPT,"contract_sha256":m.PIN,"dataset":s["dataset"],"version":s["version"],"part":s["part"],"terms_sha256":term,"subset":asset,"diagnostic":detail,"source_file_hash_available":False,"physical_validation":False,"ledger_eligible":False,"operational":False})
                report["profile"]={"status":"PRIVATE_SUBSET_RESTORED","subset":asset,"receipt":archive(store,"profile-receipt.json",canon(rec)),"depth_count":len(s["depth_m"])}
                report["stage"]="ATTEMPT_ARCHIVE"
                completed={**report,"stage":"COMPLETE","status":"REAL_MEDSEA_PRIVATE_READBACK"}
                ref=archive(store,"attempt.json",canon(seal(completed)))
                report={**completed,"private_attempt_receipt":ref}
        except Exception as e:
            report["error_type"]=type(e).__name__
    return report

def selftest():
    d=previous()
    m.verify_previous();m.verify_depth_attempt();m.diagnostic_selftest();m.selftest(m.source())
    require(len(m.source()["streams"]["profile"]["depth_m"])==24)
    class Store:
        def __init__(self): self.raw=b"synthetic"
        def stat(self,path): return {"sha256":sha(self.raw),"size":len(self.raw)}
        def get(self,path): return self.raw
    store=Store()
    ref={"sha256":sha(store.raw),"bytes":len(store.raw),"path":f"{m.PREFIX}/{sha(store.raw)}-current.nc","readback_verified":True}
    require(restore(store,ref,"current.nc",m.MAX_FILE)==store.raw)
    for bad in ({**ref,"bytes":999},{**ref,"path":"wrong"},{**ref,"readback_verified":False}):
        try: restore(store,bad,"current.nc",m.MAX_FILE)
        except ValueError: pass
        else: raise AssertionError("invalid archive ref accepted")
    from types import SimpleNamespace
    for mb in (64.01, float("nan")):
        try: m.dry_gate(SimpleNamespace(status="001",variables=["thetao"],file_size=1.,data_transfer_size=mb),["thetao"])
        except ValueError: pass
        else: raise AssertionError("invalid transfer admitted")
    require(d["streams"]["current"]["status"]=="PRIVATE_SUBSET_RESTORED")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test: selftest()
    else:
        if not a.out: p.error("--out required")
        d=seal(run())
        with a.out.open("xb") as f:f.write(canon(d))
        print("MEDSEA "+d["status"])
        raise SystemExit(0 if d["status"]=="REAL_MEDSEA_PRIVATE_READBACK" else 2)
