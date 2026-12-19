#!/usr/bin/env python3
"""Verify frozen regional evidence ZIP and optionally preserve from main only."""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import zipfile
from archive_store import GDriveStore, check_quota, LocalStore

REPO="bionic0x/meteoportinatx"
ARTIFACT=17313155520
RUN=50495417684
SIZE=2192417
SHA="db8af2871fc374d21252711429a78f6b97221e2e9cde78a83137de3d4d5ae3d2"
FORECAST_SHA="3eceed9cc656ec0b8006004c2930fd047a65e8b342e9258d43aa03e7f5667de0"
MAX_UNCOMPRESSED=128*1024*1024

def digest(raw):return hashlib.sha256(raw).hexdigest()

def verify_zip(raw):
    if len(raw)!=SIZE or digest(raw)!=SHA:raise ValueError("GitHub ZIP digest or size mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=[i for i in z.infolist() if not i.is_dir()]
        names=[i.filename for i in entries]
        if len(set(names))!=len(names) or any(
            PurePosixPath(n).is_absolute() or ".." in PurePosixPath(n).parts or "\\" in n
            for n in names):raise ValueError("unsafe or duplicate archive path")
        if sum(i.file_size for i in entries)>MAX_UNCOMPRESSED:raise ValueError("expanded ZIP exceeds bound")
        m=json.loads(z.read("manifest.json"))
        if m["schema"]!="regional-prospective-freeze/1" or m["forecast_records"]!=1340:raise ValueError("wrong manifest")
        files=m["file_sha256"]
        if len(files)!=42 or set(names)!=set(files)|{"manifest.json"}:raise ValueError("unexpected archive inventory")
        for name,expected in files.items():
            if digest(z.read(name))!=expected:raise ValueError("inner SHA mismatch: "+name)
        f=z.read("forecasts.json")
        if digest(f)!=FORECAST_SHA:raise ValueError("forecast digest mismatch")
        rows=json.loads(f)
        if len(rows)!=1340:raise ValueError("forecast count mismatch")
        frozen=dt.datetime.fromisoformat(m["frozen_at"])
        seen=set()
        for row in rows:
            r=dict(row);key=r.pop("record_sha256")
            actual=digest(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
            if key!=actual or key in seen:raise ValueError("record identity mismatch")
            seen.add(key)
            if not dt.datetime.fromisoformat(r["source_retrieved_at"])<=frozen<dt.datetime.fromisoformat(r["valid_from"]):
                raise ValueError("nonprospective row")
        return {"artifact_id":ARTIFACT,"run_id":RUN,"sha256":SHA,"bytes":SIZE,
                "inner_files_verified":len(files),"forecast_records_verified":len(rows),
                "frozen_at":m["frozen_at"],"calibrated":False,"archive_integrity_verified":True}

def preserve(store,raw):
    report=verify_zip(raw)
    rel=f"regional/prospective/{RUN}/{ARTIFACT}-{SHA}.zip"
    if check_quota(store.quota(),1_000_000_000+len(raw)) is not True:
        raise ValueError("insufficient or unknown quota")
    status=store.put(rel,raw)
    meta=store.stat(rel)
    if not meta or meta["sha256"]!=SHA or meta["size"]!=SIZE:
        raise ValueError("remote metadata mismatch")
    restored=store.get(rel)
    if restored!=raw or verify_zip(restored)!=report:
        raise ValueError("remote readback mismatch")
    return {**report,"backend":store.name,"path":rel,"status":status,"readback_verified":True,
            "durable_remote_store_verified":store.name=="gdrive"}

def main(mode):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"original.zip"
        with path.open("wb") as f:
            subprocess.run(["gh","api",f"repos/{REPO}/actions/artifacts/{ARTIFACT}/zip"],stdout=f,check=True)
        raw=path.read_bytes()
        if mode=="verify":
            result=preserve(LocalStore(Path(d)),raw)
        else:
            if os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_EVENT_NAME")!="workflow_dispatch":
                raise PermissionError("private preservation restricted to manual main execution")
            result=preserve(GDriveStore(),raw)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("verify","preserve"),default="verify")
    main(p.parse_args().mode)
