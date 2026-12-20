"""Preserve the exact frozen AROME ZIP in private Drive, no provider acquisition."""
import hashlib
import io
import json
import os
from pathlib import PurePosixPath
import zipfile

from archive_store import GDriveStore, check_quota
from alp_radiation_preserve import download_original

ARTIFACT=17370727005
RUN=50636860087
SIZE=849441966
SHA="af550f3974d07281acee1e611ea582417fc6e77c5e9e99582836b47a2acb908a"
RAW_BYTES=1182217591
FIRST_SHA="86d5770b5851db2527ec77c81bdab013c6d415edf6537756758895ea6ca6936e"
PATH=f"regional/replay-originals/{RUN}/{ARTIFACT}-{SHA}.zip"
RESERVE=1000000000


def verify(raw):
    if len(raw)!=SIZE or hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError("ZIP identity mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or any(PurePosixPath(n).is_absolute() or ".." in PurePosixPath(n).parts or "\\" in n for n in names):
            raise ValueError("unsafe ZIP")
        expected={f"SP2-{i:02d}.grib2" for i in range(1,52)}|{"report.json","capture-receipt.json"}
        if set(names)!=expected:
            raise ValueError("unexpected archive roster")
        if sum(z.getinfo(n).file_size for n in names)>RAW_BYTES+10_000_000:
            raise ValueError("unexpected expansion")
        report=json.loads(z.read("report.json"))
        receipt=json.loads(z.read("capture-receipt.json"))
        if report["cycle"]!="2026-12-20T06:00:00Z" or report["verified_endpoints"]!=51 or report["received_bytes"]!=RAW_BYTES or len(receipt)!=51:
            raise ValueError("unexpected receipt")
        total=0
        for lead,row in enumerate(receipt,1):
            if row["lead"]!=lead or row["state"]!="VERIFIED":
                raise ValueError("unexpected lead")
            data=z.read(f"SP2-{lead:02d}.grib2")
            digest=hashlib.sha256(data).hexdigest()
            if len(data)!=row["bytes"] or digest!=row["sha256"] or (lead==1 and digest!=FIRST_SHA):
                raise ValueError("GRIB identity mismatch")
            total+=len(data)
        if total!=RAW_BYTES:
            raise ValueError("raw byte total mismatch")
    return {"originals_verified":51,"raw_bytes":total,"zip_sha256":SHA}


def preserve(store,download=download_original):
    meta=store.stat(PATH)
    if meta is not None:
        if meta["size"]!=SIZE or meta["sha256"]!=SHA:
            raise ValueError("existing archive conflict")
        status="verified_existing"
    else:
        if check_quota(store.quota(),SIZE+RESERVE) is not True:
            raise RuntimeError("insufficient or unknown quota")
        raw=download(ARTIFACT)
        verify(raw)
        status=store.put(PATH,raw)
        del raw
    meta=store.stat(PATH)
    if not meta or meta["size"]!=SIZE or meta["sha256"]!=SHA:
        raise RuntimeError("remote metadata mismatch")
    result=verify(store.get(PATH))
    return {"artifact_id":ARTIFACT,"run_id":RUN,"path":PATH,"status":status,
            "backend":store.name,"readback_verified":True,**result}


if __name__=="__main__":
    if (os.environ.get("GITHUB_REPOSITORY")!="bionic0x/meteoportinatx" or
            os.environ.get("GITHUB_REF")!="refs/heads/main" or
            os.environ.get("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch")):
        raise PermissionError("trusted main only")
    print(json.dumps(preserve(GDriveStore())),flush=True)
