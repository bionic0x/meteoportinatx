#!/usr/bin/env python3
"""RC3: persistent private backend, immutable manifest last, independent readback."""
import argparse
import json
import tempfile
import urllib.error
from pathlib import Path

from alp_release import digest, inspect, restore
from alp_refresh import refresh, terrain_inputs
from archive_store import make_store
from alp_xema import capture, observe_attempts

BASE="844c139670e69383bdf655915e4bcd23c0f4223d99d48f397919abcfb0b3aba8"
TERRAIN="6ab06507fb5270d2ab3b9ec92c0eadb85a3dfd1944fcdf0106b878fb0ad1e447"


def key(h):
    if len(h)!=64 or any(c not in "0123456789abcdef" for c in h):
        raise ValueError("invalid digest")
    return "alp/objects/"+h[:2]+"/"+h


def read(store,h):
    raw=store.get(key(h))
    if digest(raw)!=h:
        raise ValueError("remote object hash mismatch")
    return raw


def put(store,raw):
    h=digest(raw)
    store.put(key(h),raw)
    if read(store,h)!=raw:
        raise ValueError("readback mismatch")
    return h


def quota_gate(store):
    q=store.quota()
    if not q or q.get("libre_bytes") is None or q["libre_bytes"]<1_000_000_000:
        raise ValueError("private archive quota unknown or insufficient")


def bootstrap(store,base,terrain):
    b,t=base.read_bytes(),terrain.read_bytes()
    f,_=inspect(b,BASE)
    terrain_inputs(t,TERRAIN,json.loads(f["alp-data.json"]))
    quota_gate(store)
    return {"base":put(store,b),"terrain":put(store,t),"readback_verified":True}


def execute(store,out):
    quota_gate(store)
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="alp-operate-") as tmp:
        tmp=Path(tmp)
        b,t=tmp/"base.zip",tmp/"terrain.zip"
        b.write_bytes(read(store,BASE))
        t.write_bytes(read(store,TERRAIN))
        local=tmp/"private"
        r=refresh(b,BASE,t,TERRAIN,local)
        # Publish each exact object before the run receipt. Remote readback mandatory.
        for p in sorted((local/"objects").glob("*/*")):
            if digest(p.read_bytes())!=p.name:
                raise ValueError("local object corrupted")
            put(store,p.read_bytes())
        raw=read(store,r["preview_sha256"])
        target=out/"ALP-preview.zip"
        target.write_bytes(raw)
        rr=restore(target,r["preview_sha256"],tmp/"restored")
        obs=tmp/"xema"
        observation={"state":"UNKNOWN","objects":{}}
        try:
            with observe_attempts() as stats:
                observation["xema_attempts"]=stats
                if capture(obs):
                    observation["state"]="CAPTURED"
        except (urllib.error.URLError,TimeoutError,ValueError,KeyError) as exc:
            observation["error_type"]=type(exc).__name__
        # Persist partial source evidence as well. Storage failures are fatal,
        # not provider UNKNOWN: never publish a false readback receipt.
        if obs.is_dir():
            observation["objects"]={p.name:put(store,p.read_bytes()) for p in sorted(obs.iterdir()) if p.is_file()}
        final={"schema":"alp-operate/1","refresh":r,"restore":rr,"observation":observation,"remote_readback_verified":True,
               "operational_release_ready":False}
        manifest=(json.dumps(final,sort_keys=True,allow_nan=False)+"\n").encode()
        h=put(store,manifest)
        # Last marker is content-addressed, not a mutable latest pointer.
        marker="alp/runs/"+h+".json"
        store.put(marker,manifest)
        if store.get(marker)!=manifest:
            raise ValueError("run receipt readback mismatch")
        (out/"receipt.json").write_bytes(manifest)
        (out/"ALP-preview.sha256").write_text(r["preview_sha256"]+"\n",encoding="ascii")
        return {"run_manifest_sha256":h,"preview_sha256":r["preview_sha256"],"remote_readback_verified":True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend",choices=("gdrive","local"),required=True)
    p.add_argument("--dest")
    sub=p.add_subparsers(dest="cmd",required=True)
    b=sub.add_parser("bootstrap")
    b.add_argument("--base",type=Path,required=True)
    b.add_argument("--terrain",type=Path,required=True)
    r=sub.add_parser("run")
    r.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    store=make_store(a.backend,a.dest)
    print(json.dumps(bootstrap(store,a.base,a.terrain) if a.cmd=="bootstrap" else execute(store,a.out)))


if __name__=="__main__":
    main()
