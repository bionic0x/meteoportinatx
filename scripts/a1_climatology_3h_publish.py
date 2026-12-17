"""Preserve an exact blocked 3h climatology table, without approving it."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import urllib.parse

import a1_climatology_3h as clim
import nwp_archivo_release as arc

REPO="bionic0x/meteoportinatx"
TAG="archivo-a1-climatologia-3h-2026-12"
SHA="98b8d8e32f85486261c3836628bd82d5bfd16121bc28906a24b9f07ae7178158"
NAME="climatology-3h-"+SHA+".json"
MAN="climatology-3h-"+SHA+".manifest.json"


def verify(raw):
    if arc.sha256(raw)!=SHA:
        raise ValueError("unexpected historical table version")
    r=json.loads(raw)
    if (r["kind"]!=clim.KIND or r["status"]!="BLOCKED_SOURCE_VERSION"
            or r["source_capture_id"]!=clim.source.CID
            or r["source_manifest_sha256"]!=clim.source.MANIFEST_SHA
            or r["operational_reference"] is not False or r["approved_bins"]!=0
            or r["campaign_started"] is not False or len(r["bins"])!=480
            or any(b["operational_reference"] is not False for b in r["bins"])):
        raise ValueError("invalid candidate state")
    return {"kind":"A1_BLOCKED_CLIMATOLOGY_3H_MANIFEST","filename":NAME,"sha256":SHA,
            "source_manifest_sha256":r["source_manifest_sha256"],
            "source_capture_id":r["source_capture_id"],"bytes":len(raw),
            "status":"BLOCKED_SOURCE_VERSION","operational_reference":False,
            "derivation_run":50114425653,"attribution":r["attribution"]}


def manifest(raw):
    return (json.dumps(verify(raw),sort_keys=True,ensure_ascii=False,indent=2)+"\n").encode()


def release(token,create=False,http=arc._http):
    url=f"{arc.API}/repos/{REPO}/releases"
    status,rel=http("GET",url+"/tags/"+TAG,token)
    if status==404 and create:
        body=json.dumps({"tag_name":TAG,"name":"A1 3h climatology — blocked candidate","prerelease":True,
                         "make_latest":"false","body":"Météo-France HOR Licence Ouverte 2.0. Derived from exact pinned 2015–2024 historical candidate. BLOCKED_SOURCE_VERSION; no operational reference or skill claim."}).encode()
        status,rel=http("POST",url,token,body)
    if status not in (200,201):
        raise RuntimeError(f"release HTTP {status}")
    return rel


def assets(rel,token,http):
    return {a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{REPO}/releases/{rel['id']}/assets",token,"list 3h candidate")}


def publish(path,token,http=arc._http,bajar=arc._bajar):
    if not token:
        raise ValueError("missing write token")
    raw=Path(path).read_bytes()
    man=manifest(raw)
    rel=release(token,True,http);aa=assets(rel,token,http)
    for name,data in ((NAME,raw),(MAN,man)):
        digest=arc.sha256(data)
        if name in aa:
            a=aa[name]
            got=(a.get("digest") or "").removeprefix("sha256:") or arc.sha256(bajar(a,token))
            if got!=digest:
                raise ValueError("immutable candidate conflict")
            continue
        url=f"{arc.UPLOADS}/repos/{REPO}/releases/{rel['id']}/assets?"+urllib.parse.urlencode({"name":name})
        status,result=http("POST",url,token,data,"application/json")
        if status not in (200,201) or (result.get("digest") and result["digest"]!="sha256:"+digest):
            raise ValueError("publication failed")
    print(json.dumps({"tag":TAG,"published":True,"sha256":SHA,"manifest_sha256":arc.sha256(man),"operational_reference":False}))


def restore(token,http=arc._http,bajar=arc._bajar):
    aa=assets(release(token,False,http),token,http)
    raw=bajar(aa[NAME],token);man=bajar(aa[MAN],token)
    if manifest(raw)!=man:
        raise ValueError("invalid remote manifest")
    with tempfile.TemporaryDirectory(prefix="a1-3h-replay-") as tmp:
        path=Path(tmp)/"candidate.json"
        clim.build(path,token)
        if path.read_bytes()!=raw:
            raise ValueError("remote table not reproducible")
    print(json.dumps({"tag":TAG,"restored_identical":True,"sha256":SHA,"manifest_sha256":arc.sha256(man),"operational_reference":False}))


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("command",choices=("publish","restore"))
    a.add_argument("--file",type=Path)
    v=a.parse_args();token=os.environ.get("GITHUB_TOKEN")
    if v.command=="publish":
        publish(v.file,token)
    else:
        restore(token)
