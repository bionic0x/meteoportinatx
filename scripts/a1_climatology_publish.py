"""Publish the restored, blocked A1.5c historical candidate without promoting it.

The approved input is one specific verified artifact, never a new download from MF.
No forecast or baseline activation; no overwrite of a remote asset.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile
import urllib.parse

import a1_climatology as clim
import nwp_archivo_release as arc

CID = "50040162781-1"
MANIFEST_SHA = "5a595313f187c5e1c92a04341712a807211519f5b1857b679165663d9f3967fa"
TAG = "archivo-a1-climatologia-2026-12"
REPO = "bionic0x/meteoportinatx"


def verify(folder):
    folder=Path(folder)
    man=folder/f"captura-{CID}.manifest.json"
    tar=folder/f"captura-{CID}.tar.gz"
    if arc.sha256(man.read_bytes())!=MANIFEST_SHA:
        raise ValueError("unexpected historical version")
    m=json.loads(man.read_bytes())
    if m["kind"]!=clim.KIND or m["marca"]!=CID or m["tar"]!=tar.name or m["operational_reference"] is not False:
        raise ValueError("unexpected package")
    if arc.verificar(tar,man):
        raise ValueError("package corrupt")
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/"restored"
        if clim.restore(folder,CID,MANIFEST_SHA,dest):
            raise ValueError("restoration failed")
        report=json.loads((dest/"climatology.json").read_bytes())
        if report["candidate_status"]!="BLOCKED_SOURCE_VERSION" or report["eligible_candidate_bins"]!=0 or report["operational_reference"] is not False:
            raise ValueError("candidate state changed")
    return tar,man


def release(token,create=False,http=arc._http):
    url=f"{arc.API}/repos/{REPO}/releases"
    status,rel=http("GET",url+"/tags/"+TAG,token)
    if status==404 and create:
        body=json.dumps({"tag_name":TAG,"name":"A1 climatology 2015–2024 — blocked candidate",
            "prerelease":True,"make_latest":"false","body":"Météo-France HOR, Licence Ouverte 2.0. Frozen historical candidate, BLOCKED_SOURCE_VERSION. Two GEO-07 input hashes differ; no baseline activation or skill claim. Exact restored subset and table, not full source department files."}).encode()
        status,rel=http("POST",url,token,body)
    if status not in (200,201):
        raise RuntimeError(f"release HTTP {status}")
    return rel


def assets(rel,token,http):
    return {a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{REPO}/releases/{rel['id']}/assets",token,"list climatology")}


def publish(folder,token,http=arc._http,bajar=arc._bajar):
    if not token:
        raise ValueError("missing token")
    tar,man=verify(folder)
    rel=release(token,True,http)
    existing=assets(rel,token,http)
    for f in (tar,man):
        data=f.read_bytes()
        digest=arc.sha256(data)
        if f.name in existing:
            a=existing[f.name]
            got=(a.get("digest") or "").removeprefix("sha256:") or arc.sha256(bajar(a,token))
            if got!=digest:
                raise ValueError("immutable asset conflict")
            continue
        url=f"{arc.UPLOADS}/repos/{REPO}/releases/{rel['id']}/assets?"+urllib.parse.urlencode({"name":f.name})
        status,result=http("POST",url,token,data,"application/gzip" if f==tar else "application/json")
        if status not in (200,201) or (result.get("digest") and result["digest"]!="sha256:"+digest):
            raise ValueError("publication failed")
    print(json.dumps({"tag":TAG,"capture_id":CID,"manifest_sha256":MANIFEST_SHA,"published":True,"operational_reference":False}))


def restore(token,http=arc._http,bajar=arc._bajar):
    aa=assets(release(token,False,http),token,http)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        for suffix in ("manifest.json","tar.gz"):
            name=f"captura-{CID}.{suffix}"
            (folder/name).write_bytes(bajar(aa[name],token))
        verify(folder)
    print(json.dumps({"tag":TAG,"capture_id":CID,"manifest_sha256":MANIFEST_SHA,"remote_restore_verified":True,"operational_reference":False}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["publish","restore"])
    parser.add_argument("--dir",type=Path)
    a=parser.parse_args()
    token=os.environ.get("GITHUB_TOKEN")
    if a.command=="publish":
        publish(a.dir,token)
    else:
        restore(token)


if __name__=="__main__":
    main()
