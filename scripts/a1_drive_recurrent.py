"""Incremental, immutable second-provider copy of all complete public A1 captures."""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path

import a1_drive_seed as seed
import nwp_archivo_release as arc
import archive_store as stores

FAMILIES={"nwp":("archivo-a1-",seed.nwp.KIND),"mf":("archivo-a1-mf-",seed.mf.KIND),
          "ensemble":("archivo-a1-ensemble-",seed.ens.probe.KIND)}
PREFIX=seed.PREFIX+"/recurrent"
MAX_BATCH=24
ASSET=re.compile(r"captura-([0-9]+-[0-9]+)\.(manifest\.json|tar\.gz)")


def inventory(token,http=arc._http):
    result={}; incomplete=[]
    for rel in arc._paginado(http,f"{arc.API}/repos/{seed.REPO}/releases",token,"list A1 releases"):
        tag=rel.get("tag_name","")
        family=next((k for k,(prefix,_) in FAMILIES.items() if re.fullmatch(re.escape(prefix)+r"\d{4}-\d{2}",tag)),None)
        if family is None:
            continue
        grouped={}
        for a in arc._paginado(http,f"{arc.API}/repos/{seed.REPO}/releases/{rel['id']}/assets",token,"list A1 assets"):
            m=ASSET.fullmatch(a["name"])
            if not m:
                continue
            d=grouped.setdefault(m[1],{})
            if m[2] in d:
                raise ValueError("duplicate release asset")
            d[m[2]]=a
        for cid,assets in grouped.items():
            key=(family,cid)
            if set(assets)!={"manifest.json","tar.gz"}:
                incomplete.append([family,cid]);continue
            if key in result:
                raise ValueError("duplicate capture across releases")
            result[key]=(tag,assets)
    return result,incomplete


def receipt_path(family,cid):
    if family not in FAMILIES:
        raise ValueError("invalid family")
    seed.nwp.check_id(cid)
    return f"{PREFIX}/receipts/{family}/{cid}.json"


def batch_path(digest):
    seed.nwp.check_sha(digest)
    return f"{PREFIX}/batches/{digest}.json"


def descriptor(family,cid,tag,raw,tar):
    receipt_path(family,cid)
    prefix,kind=FAMILIES[family]
    if not re.fullmatch(re.escape(prefix)+r"\d{4}-\d{2}",tag):
        raise ValueError("wrong namespace")
    m=json.loads(raw)
    if m["kind"]!=kind or m["marca"]!=cid or m["tar"]!=f"captura-{cid}.tar.gz" or m.get("tag",tag)!=tag or arc.verificar_bytes(tar,m):
        raise ValueError("invalid archive package")
    with tempfile.TemporaryDirectory(prefix="a1-recurrent-") as tmp:
        folder=Path(tmp);dest=folder/"restored"
        r=arc.extraer(tar,m,dest)
        if r["errores"] or r["conflictos"] or r["nuevos"]!=len(m["ficheros"]):
            raise ValueError("restore incomplete")
        if family=="nwp":
            if seed.nwp.validate_capture(dest)!=m["summary"]:
                raise ValueError("NWP replay mismatch")
        elif family=="mf":
            if seed.mf.validate(dest)!=m["summary"]:
                raise ValueError("MF replay mismatch")
        else:
            (folder/f"captura-{cid}.manifest.json").write_bytes(raw)
            (folder/f"captura-{cid}.tar.gz").write_bytes(tar)
            _,_,summary=seed.ens.validate(folder,cid,seed.file_digest(raw))
            if summary["tag"]!=tag:
                raise ValueError("ensemble namespace mismatch")
    return {"family":family,"capture_id":cid,"tag":tag,"files":r["nuevos"],
            "manifest_sha256":seed.file_digest(raw),"tar_sha256":seed.file_digest(tar),
            "campaign_receipt":False}


def fetch(a,token,bajar=arc._bajar):
    raw=bajar(a,token)
    digest=seed.file_digest(raw)
    if a.get("digest") and a["digest"]!="sha256:"+digest:
        raise ValueError("GitHub digest mismatch")
    return raw


def verify_receipt(store,d):
    path=receipt_path(d["family"],d["capture_id"])
    if store.get(path)!=seed.encode(d):
        raise ValueError("receipt mismatch")
    raw=store.get(seed.object_path(d["manifest_sha256"]))
    tar=store.get(seed.object_path(d["tar_sha256"]))
    if descriptor(d["family"],d["capture_id"],d["tag"],raw,tar)!=d:
        raise ValueError("restored archive mismatch")
    return d["files"]


def copy(store,token,limit=MAX_BATCH):
    if not 1<=limit<=MAX_BATCH:
        raise ValueError("invalid batch bound")
    inv,incomplete=inventory(token)
    if not inv:
        raise ValueError("empty release inventory")
    # Listing is complete across monthly tags. The backlog is explicit, never discarded.
    pending=[];known=[]
    names={f:set(store.list(f"{PREFIX}/receipts/{f}")) for f in FAMILIES}
    for (family,cid),(tag,aa) in sorted(inv.items()):
        path=receipt_path(family,cid)
        if cid+".json" not in names[family]:
            pending.append((family,cid,tag,aa));continue
        d=json.loads(store.get(path))
        if (d["family"],d["capture_id"],d["tag"])!=(family,cid,tag):
            raise ValueError("receipt identity mismatch")
        # A changed release asset is never silently accepted under a known ID.
        for suffix,k in (("manifest.json","manifest_sha256"),("tar.gz","tar_sha256")):
            digest=aa[suffix].get("digest")
            if digest is not None:
                if digest!="sha256:"+d[k]:
                    raise ValueError("release identity changed")
            elif seed.file_digest(fetch(aa[suffix],token))!=d[k]:
                raise ValueError("release identity changed")
            stat=store.stat(seed.object_path(d[k]))
            if stat is None or stat.get("sha256")!=d[k]:
                raise ValueError("missing or changed Drive object")
        known.append(d)
    if stores.check_quota(store.quota(),1_000_000_000) is not True:
        raise ValueError("quota not verified")
    copied=[]
    for family,cid,tag,aa in pending[:limit]:
        raw=fetch(aa["manifest.json"],token);tar=fetch(aa["tar.gz"],token)
        if stores.check_quota(store.quota(),1_000_000_000+len(raw)+len(tar)) is not True:
            raise ValueError("insufficient Drive space")
        d=descriptor(family,cid,tag,raw,tar)
        seed.put_checked(store,seed.object_path(d["manifest_sha256"]),raw)
        seed.put_checked(store,seed.object_path(d["tar_sha256"]),tar)
        seed.put_checked(store,receipt_path(family,cid),seed.encode(d))
        copied.append(d)
    # Recheck at least the last known capture in each family, even if nothing is new.
    audit=list(copied)
    for family in FAMILIES:
        rows=[d for d in known if d["family"]==family]
        if rows:
            audit.append(max(rows,key=lambda d:tuple(map(int,d["capture_id"].split("-")))))
    batch={"kind":"A1_RECURRENT_EXPERIMENTAL_BACKUP","inventory":len(inv),
           "already_known":len(known),"copied":len(copied),"pending":len(pending)-len(copied),
           "incomplete":sorted(incomplete),"audit":audit,"campaign_receipt":False}
    raw=seed.encode(batch);digest=seed.file_digest(raw)
    seed.put_checked(store,batch_path(digest),raw)
    return {**batch,"manifest_sha256":digest}


def restore(store,digest):
    raw=store.get(batch_path(digest))
    if seed.file_digest(raw)!=digest:
        raise ValueError("batch digest mismatch")
    batch=json.loads(raw)
    if batch["kind"]!="A1_RECURRENT_EXPERIMENTAL_BACKUP" or batch["campaign_receipt"] or not batch["audit"]:
        raise ValueError("invalid batch")
    count=sum(verify_receipt(store,d) for d in batch["audit"])
    return {"manifest_sha256":digest,"restored_packages":len(batch["audit"]),"restored_files":count,
            "pending":batch["pending"],"incomplete":batch["incomplete"],"source":"gdrive_only",
            "remote_readback_verified":True,"campaign_receipt":False}


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("command",choices=("copy","restore"));a.add_argument("--digest")
    v=a.parse_args()
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("GITHUB_REPOSITORY")!=seed.REPO
            or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push","schedule","workflow_dispatch")):
        raise ValueError("trusted main required")
    with tempfile.TemporaryDirectory(prefix="a1-recurrent-drive-",dir=os.environ["RUNNER_TEMP"]) as tmp:
        store=stores.GDriveStore(state_dir=Path(tmp)/"sessions")
        if v.command=="copy":
            result=copy(store,os.environ.get("GITHUB_TOKEN"))
            seed.nwp.outvar("digest",result["manifest_sha256"])
        else:
            result=restore(store,v.digest)
        print(json.dumps({k:v for k,v in result.items() if k!="audit"},sort_keys=True))
        # A partial upload is preserved and independently checked, but is not full coverage.
        if v.command=="restore" and (result["pending"] or result["incomplete"]):
            raise SystemExit(2)


if __name__=="__main__":
    main()
