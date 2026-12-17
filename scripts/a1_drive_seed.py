"""Second-provider backup of fixed, already-public A1 experimental packages.

This is not the private scientific ledger. OAuth is restricted to trusted main.
The restore path never consults GitHub; its index digest is supplied independently.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile

import archive_store as storelib
import nwp_archivo_release as arc
import nwp_station_archive as nwp
import a1_mf_matching as mf
import a1_ensemble_archive as ens
import a1_climatology_publish as clim
import a1_climatology_3h as clim3
import a1_climatology_3h_publish as pub3

REPO="bionic0x/meteoportinatx"
PREFIX="a1/experimental/v1"
SPECS={
    "nwp":("archivo-a1-2026-12","50030990706-1","581d64a39778db1bcadaf2f6fac2003ce5d2abd46de24628f4228b0a8f71c120",nwp.KIND),
    "mf":("archivo-a1-mf-2026-12","50112219475-1","19f4f3ab6f3e3da44b758ef2abe0029c725a3841d7d46f6c52ba8da0b96710f0",mf.KIND),
    "ensemble":("archivo-a1-ensemble-2026-12",ens.SEED,ens.SEED_SHA,ens.probe.KIND),
    "climatology":(clim.TAG,clim.CID,clim.MANIFEST_SHA,clim.clim.KIND),
}
KIND="A1_EXPERIMENTAL_SECOND_PROVIDER_SEED"
MAX_FILE=32_000_000


def expected_paths():
    return {f"{k}/captura-{cid}.{suffix}" for k,(_,cid,_,_) in SPECS.items() for suffix in ("manifest.json","tar.gz")} | {"climatology-3h/"+pub3.NAME,"climatology-3h/"+pub3.MAN}


def file_digest(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_FILE:
        raise ValueError("invalid seed object size")
    return arc.sha256(raw)


def index_for(files):
    if set(files)!=expected_paths():
        raise ValueError("unexpected seed inventory")
    return {"kind":KIND,"files":{k:{"sha256":file_digest(v),"bytes":len(v)} for k,v in sorted(files.items())},
            "campaign_started":False,"official_ledger_records":0,"operational_reference":False}


def encode(x):
    return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()


def object_path(digest):
    nwp.check_sha(digest)
    return PREFIX+"/objects/"+digest[:2]+"/"+digest


def index_path(digest):
    nwp.check_sha(digest)
    return PREFIX+"/manifests/"+digest+".json"


def put_checked(store,path,raw):
    have=store.stat(path)
    digest=file_digest(raw)
    if have is not None:
        if have.get("sha256")!=digest or store.get(path)!=raw:
            raise ValueError("remote immutable object conflict")
        return False
    store.put(path,raw)
    if store.get(path)!=raw:
        raise ValueError("remote write/read mismatch")
    return True


def download_release(tag,names,token,http=arc._http,bajar=arc._bajar):
    st,rel=http("GET",f"{arc.API}/repos/{REPO}/releases/tags/{tag}",token)
    if st!=200:
        raise RuntimeError("seed release unavailable")
    aa={a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{REPO}/releases/{rel['id']}/assets",token,"list seed")}
    out={}
    for name in names:
        a=aa[name];raw=bajar(a,token)
        if a.get("digest") and a["digest"]!="sha256:"+file_digest(raw):
            raise ValueError("release asset digest mismatch")
        out[name]=raw
    return out


def download(token):
    files={}
    for name,(tag,cid,_,_) in SPECS.items():
        for path,raw in download_release(tag,[f"captura-{cid}.manifest.json",f"captura-{cid}.tar.gz"],token).items():
            files[name+"/"+path]=raw
    for name,raw in download_release(pub3.TAG,[pub3.NAME,pub3.MAN],token).items():
        files["climatology-3h/"+name]=raw
    return files


def validate(files):
    index_for(files)
    with tempfile.TemporaryDirectory(prefix="a1-drive-verify-") as tmp:
        root=Path(tmp);counts={}
        for name,(_,cid,expected,kind) in SPECS.items():
            folder=root/name;folder.mkdir()
            basename=f"captura-{cid}"
            raw=files[name+"/"+basename+".manifest.json"]
            tar=files[name+"/"+basename+".tar.gz"]
            if file_digest(raw)!=expected:
                raise ValueError("pinned manifest mismatch")
            m=json.loads(raw)
            if m["kind"]!=kind or m["marca"]!=cid or m["tar"]!=basename+".tar.gz" or arc.verificar_bytes(tar,m):
                raise ValueError("invalid seed package")
            dest=folder/"restored"
            r=arc.extraer(tar,m,dest)
            if r["errores"] or r["conflictos"] or r["nuevos"]!=len(m["ficheros"]):
                raise ValueError("incomplete seed restore")
            counts[name]=r["nuevos"]
            if name=="nwp":
                if nwp.validate_capture(dest)!=m["summary"]:
                    raise ValueError("NWP diagnostic mismatch")
            elif name=="mf":
                if mf.validate(dest)!=m["summary"]:
                    raise ValueError("MF diagnostic mismatch")
            elif name=="ensemble":
                (folder/(basename+".manifest.json")).write_bytes(raw)
                (folder/(basename+".tar.gz")).write_bytes(tar)
                ens.validate(folder,cid,expected)
            else:
                prov=json.loads((dest/"provenance.json").read_bytes())
                report=json.loads((dest/"climatology.json").read_bytes())
                if clim.clim.table(dest,prov["stations"],prov["sources"])!=report:
                    raise ValueError("historical candidate mismatch")
                if report["candidate_status"]!="BLOCKED_SOURCE_VERSION" or report["operational_reference"] or report["eligible_candidate_bins"]!=0:
                    raise ValueError("unexpected historical approval")
                derived=clim3.table(dest,prov)
                derived_raw=(json.dumps(derived,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
                if derived_raw!=files["climatology-3h/"+pub3.NAME]:
                    raise ValueError("3h candidate replay mismatch")
        if pub3.manifest(files["climatology-3h/"+pub3.NAME])!=files["climatology-3h/"+pub3.MAN]:
            raise ValueError("invalid 3h manifest")
    return counts


def push(files,store):
    counts=validate(files)
    idx=index_for(files);raw=encode(idx);digest=file_digest(raw)
    if storelib.check_quota(store.quota(),1_000_000_000+sum(len(v) for v in files.values())) is not True:
        raise ValueError("quota not verified")
    added=sum(put_checked(store,object_path(file_digest(v)),v) for v in files.values())
    put_checked(store,index_path(digest),raw)
    return {"status":"COPIED_EXPERIMENTAL_SEED","manifest_sha256":digest,"objects":len(files),
            "new_objects":added,"package_files":counts,"official_ledger_records":0,"campaign_receipt":False}


def restore(digest,store):
    raw=store.get(index_path(digest))
    if file_digest(raw)!=digest:
        raise ValueError("Drive manifest mismatch")
    idx=json.loads(raw)
    if set(idx["files"])!=expected_paths():
        raise ValueError("invalid Drive inventory")
    files={}
    for name,v in idx["files"].items():
        data=store.get(object_path(v["sha256"]))
        if file_digest(data)!=v["sha256"] or len(data)!=v["bytes"]:
            raise ValueError("Drive object mismatch")
        files[name]=data
    if index_for(files)!=idx or encode(idx)!=raw:
        raise ValueError("Drive inventory mismatch")
    return {"status":"RESTORED_EXPERIMENTAL_SEED","manifest_sha256":digest,"objects":len(files),
            "package_files":validate(files),"remote_readback_verified":True,
            "source":"gdrive_only","official_ledger_records":0,"campaign_receipt":False}


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("command",choices=("push","restore"))
    a.add_argument("--digest")
    v=a.parse_args()
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("GITHUB_REPOSITORY")!=REPO
            or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch")):
        raise ValueError("trusted main workflow required")
    with tempfile.TemporaryDirectory(prefix="a1-drive-sessions-",dir=os.environ["RUNNER_TEMP"]) as tmp:
        store=storelib.GDriveStore(state_dir=Path(tmp)/"sessions")
        if v.command=="push":
            result=push(download(os.environ.get("GITHUB_TOKEN")),store)
            nwp.outvar("manifest_sha",result["manifest_sha256"])
        else:
            result=restore(v.digest,store)
        print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
