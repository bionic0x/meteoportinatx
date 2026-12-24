"""Immutable private archive of both frozen AROME thermal acquisition ZIPs."""
from hashlib import sha256
import io
import json
import os
import zipfile

from archive_store import GDriveStore, check_quota
from alp_radiation_preserve import download_original

PINS={
    17373476432:{"run":50643318776,"size":500665230,"sha":"05b0e24138c36297b707e92788cf8849cb2f24f0539bc51d0c043f8a82529a46",
                 "fields":{"IP1.grib2":(548626660,"c86294beb38112745208c41412d9295b9952b5225da2495e36ed721ed14591cb"),
                           "SP2.grib2":(50442895,"e4c94c84f4cd6e8f5cea784db1a127ebd5ecb6282b82ff4cf6202cd8e7c425ca")}},
    17373103882:{"run":50644243829,"size":49767415,"sha":"27a606caa91431f0e995500d6581412de9c2e520da73f6b6688bbb83de8ffebc",
                 "fields":{"SP1.grib2":(59867719,"cb5938d86c9e0396365ccf23146d39392dae44e9bca45ecbe7b6e93caed47cc7")}}
}
RESERVE=1000000000


def verify(raw,pin):
    if len(raw)!=pin["size"] or sha256(raw).hexdigest()!=pin["sha"]:
        raise ValueError("archive ZIP identity mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or set(names)!=(set(pin["fields"])|{"receipt.json"}):
            raise ValueError("unexpected archive roster")
        receipt=json.loads(z.read("receipt.json"))
        if receipt["cycle"]!="2026-12-20T06:00:00Z":
            raise ValueError("wrong cycle")
        verified={}
        for name,(size,digest) in pin["fields"].items():
            if z.getinfo(name).file_size!=size:
                raise ValueError("wrong expanded size")
            h=sha256()
            with z.open(name) as f:
                for block in iter(lambda:f.read(1024**2),b""):
                    h.update(block)
            if h.hexdigest()!=digest:
                raise ValueError("raw GRIB hash mismatch")
            row=receipt["packages"][name.split(".")[0]]
            if row["sha256"]!=digest or row["bytes"]!=size or row["state"]!="VERIFIED":
                raise ValueError("receipt mismatch")
            verified[name]={"bytes":size,"sha256":digest}
    return verified


def preserve(store,download=download_original,pins=PINS):
    paths={a:f"regional/replay-originals/{p['run']}/{a}-{p['sha']}.zip" for a,p in pins.items()}
    missing=[]
    for a,p in pins.items():
        meta=store.stat(paths[a])
        if meta is None:
            missing.append(a)
        elif meta["size"]!=p["size"] or meta["sha256"]!=p["sha"]:
            raise ValueError("existing archive conflict")
    if missing and check_quota(store.quota(),sum(pins[a]["size"] for a in missing)+RESERVE) is not True:
        raise RuntimeError("insufficient or unknown quota")
    results=[]
    for a,p in pins.items():
        path=paths[a]
        if a in missing:
            raw=download(a)
            verify(raw,p)
            status=store.put(path,raw)
            del raw
        else:
            status="verified_existing"
        meta=store.stat(path)
        if not meta or meta["size"]!=p["size"] or meta["sha256"]!=p["sha"]:
            raise ValueError("remote metadata mismatch")
        fields=verify(store.get(path),p)
        row={"artifact_id":a,"path":path,"status":status,"zip_sha256":p["sha"],
             "readback_verified":True,"fields":fields}
        results.append(row)
        print(json.dumps(row),flush=True)
    return {"archives_verified":len(results),"original_fields_verified":sum(len(r["fields"]) for r in results),
            "backend":store.name,"results":results}


if __name__=="__main__":
    if (os.environ.get("GITHUB_REPOSITORY")!="bionic0x/meteoportinatx" or
        os.environ.get("GITHUB_REF")!="refs/heads/main" or
        os.environ.get("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch")):
        raise PermissionError("trusted main only")
    print(json.dumps(preserve(GDriveStore())),flush=True)
