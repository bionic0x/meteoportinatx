"""Independent Drive-only restoration of the frozen AROME original."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

from archive_store import GDriveStore
from arome_original_preserve import PATH, SIZE, SHA, verify


def restore(store, target):
    if target.exists():
        raise FileExistsError("restore target already exists")
    meta=store.stat(PATH)
    if not meta or meta["size"]!=SIZE or meta["sha256"]!=SHA:
        raise ValueError("private original missing or conflicting")
    data=store.get(PATH)
    report=verify(data)
    with target.open("xb") as f:
        f.write(data)
    del data
    with target.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=SHA or target.stat().st_size!=SIZE:
        raise ValueError("restored file differs")
    return {"source":"private_drive_only","github_fallback":False,"restored_zip_bytes":SIZE,
            "restored_zip_sha256":digest,"readback_verified":True,**report}


if __name__=="__main__":
    if (os.environ.get("GITHUB_REPOSITORY")!="bionic0x/meteoportinatx" or
            os.environ.get("GITHUB_REF")!="refs/heads/main" or
            os.environ.get("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch")):
        raise PermissionError("trusted main only")
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(restore(GDriveStore(),Path(d)/"original.zip")),flush=True)
