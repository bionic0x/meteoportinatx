"""Durable A1 ensemble diagnostic archive. Preserve, never promote uncertain runs."""
import argparse
import json
import os
import re
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path

import a1_ensemble_probe as probe
import nwp_archivo_release as arc
import nwp_station_archive as archive

REPO="bionic0x/meteoportinatx"
SEED="50089040993-1"
SEED_SHA="6c8b8361dc06d549fb823a212a3cf7a2895911026267fe90b42bbd4d2f7e1fcc"
TAG_RE=re.compile(r"archivo-a1-ensemble-\d{4}-\d{2}")


def validate(folder,cid,expected=None):
    archive.check_id(cid)
    folder=Path(folder)
    man=folder/f"captura-{cid}.manifest.json"
    tar=folder/f"captura-{cid}.tar.gz"
    digest=arc.sha256(man.read_bytes())
    if (expected is not None and digest!=expected) or (cid==SEED and digest!=SEED_SHA):
        raise ValueError("manifest hash mismatch")
    m=json.loads(man.read_bytes())
    if m["kind"]!=probe.KIND or m["marca"]!=cid or m["tar"]!=tar.name or arc.verificar(tar,man):
        raise ValueError("invalid ensemble package")
    with tempfile.TemporaryDirectory(prefix="a1-ensemble-restore-") as tmp:
        root=Path(tmp)/"source"
        r=arc.extraer(tar.read_bytes(),m,root)
        if r["errores"] or r["conflictos"] or r["nuevos"]!=len(m["ficheros"]):
            raise ValueError("incomplete restoration")
        report=json.loads((root/"report.json").read_bytes())
        if report["kind"]!=probe.KIND or report["capture_id"]!=cid or report["campaign_started"] is not False or report["scoring_eligible"] is not False:
            raise ValueError("invalid diagnostic state")
        stations={s["station_id"]:s for s in probe.p.select_stations()}
        expected_keys={model+"-"+sid for model in probe.MODELS for sid in stations}
        if set(report["stations"])!=expected_keys:
            raise ValueError("unexpected combinations")
        counts={"captured":0,"windows":0,"stable_windows":0,"unverified_windows":0}
        for stem,row in report["stations"].items():
            model,sid=row["model"],row["station_id"]
            if stem!=model+"-"+sid or model not in probe.MODELS or sid not in stations:
                raise ValueError("invalid station/model identity")
            if row["status"]=="UNKNOWN":
                continue
            if row["status"]!="CAPTURED_DIAGNOSTIC":
                raise ValueError("invalid row status")
            raw=(root/(stem+"-raw.json")).read_bytes()
            if arc.sha256(raw)!=row["raw_sha256"]:
                raise ValueError("raw source hash mismatch")
            cut=datetime.fromisoformat(row["cutoff_at"].replace("Z","+00:00"))
            rebuilt=probe.response(raw,stations[sid],model,cut)
            if rebuilt!=json.loads((root/(stem+"-windows.json")).read_bytes()):
                raise ValueError("ensemble windows do not reproduce")
            meta,run=probe.meta_status((root/(stem+"-before.json")).read_bytes(),(root/(stem+"-after.json")).read_bytes(),cut)
            if (meta,run)!=(row["metadata_status"],row["run_reported_at"]):
                raise ValueError("run provenance does not reproduce")
            n=len(rebuilt["records"])
            if n!=row["windows"] or len(rebuilt["member_ids"])!=row["member_count"]:
                raise ValueError("ensemble counts mismatch")
            counts["captured"]+=1
            counts["windows"]+=n
            counts["stable_windows" if meta=="STABLE_METADATA_NOT_PROVIDER_ATTESTED" else "unverified_windows"]+=n
        if not counts["windows"]:
            raise ValueError("no diagnostic windows")
        summary={**counts,"capture_id":cid,"manifest_sha256":digest,"restored_files":r["nuevos"],
                 "tag":"archivo-a1-ensemble-"+report["as_of"][:7],"scoring_eligible":False,"campaign_started":False}
        if not TAG_RE.fullmatch(summary["tag"]):
            raise ValueError("invalid archive month")
    return tar,man,summary


def release(tag,token,create=False,http=arc._http):
    if not TAG_RE.fullmatch(tag):
        raise ValueError("invalid namespace")
    url=f"{arc.API}/repos/{REPO}/releases"
    status,rel=http("GET",url+"/tags/"+tag,token)
    if status==404 and create:
        body=json.dumps({"tag_name":tag,"name":"A1 ensemble diagnostic "+tag[-7:],
          "prerelease":True,"make_latest":"false","body":probe.ATTRIBUTION+" Raw members, metadata and reproducible diagnostic windows only. Stable metadata is not run attestation. Not calibrated or an official forecast."}).encode()
        status,rel=http("POST",url,token,body)
    if status not in (200,201):
        raise RuntimeError(f"release HTTP {status}")
    return rel


def assets(rel,token,http):
    return {a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{REPO}/releases/{rel['id']}/assets",token,"list ensemble")}


def publish(folder,cid,sha,token,http=arc._http,bajar=arc._bajar):
    if not token:
        raise ValueError("missing token")
    tar,man,summary=validate(folder,cid,sha)
    rel=release(summary["tag"],token,True,http);aa=assets(rel,token,http)
    for f in (tar,man):
        raw=f.read_bytes();digest=arc.sha256(raw)
        if f.name in aa:
            a=aa[f.name]
            got=(a.get("digest") or "").removeprefix("sha256:") or arc.sha256(bajar(a,token))
            if got!=digest:
                raise ValueError("immutable asset conflict")
            continue
        url=f"{arc.UPLOADS}/repos/{REPO}/releases/{rel['id']}/assets?"+urllib.parse.urlencode({"name":f.name})
        status,resp=http("POST",url,token,raw,"application/gzip" if f==tar else "application/json")
        if status not in (200,201) or (resp.get("digest") and resp["digest"]!="sha256:"+digest):
            raise ValueError("asset upload failed")
    print(json.dumps({**summary,"published":True}))


def restore(tag,cid,sha,token,http=arc._http,bajar=arc._bajar):
    archive.check_id(cid);archive.check_sha(sha)
    aa=assets(release(tag,token,False,http),token,http)
    with tempfile.TemporaryDirectory(prefix="a1-ensemble-remote-") as tmp:
        folder=Path(tmp)
        for suffix in ("manifest.json","tar.gz"):
            name=f"captura-{cid}.{suffix}"
            (folder/name).write_bytes(bajar(aa[name],token))
        _,_,summary=validate(folder,cid,sha)
    if summary["tag"]!=tag:
        raise ValueError("release month mismatch")
    print(json.dumps({**summary,"restored_identical":True,"same_provider_backup":True}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    for name in ("inspect","publish","restore"):
        s=sub.add_parser(name);s.add_argument("--id",required=True)
        if name!="inspect":
            s.add_argument("--manifest-sha",required=True)
        if name=="restore":
            s.add_argument("--tag",required=True)
        else:
            s.add_argument("--dir",required=True,type=Path)
    a=parser.parse_args();token=os.environ.get("GITHUB_TOKEN")
    if a.cmd=="inspect":
        _,_,summary=validate(a.dir,a.id)
        for k in ("capture_id","manifest_sha256","tag"):
            archive.outvar(k,summary[k])
        print(json.dumps(summary))
    elif a.cmd=="publish":
        publish(a.dir,a.id,a.manifest_sha,token)
    else:
        restore(a.tag,a.id,a.manifest_sha,token)


if __name__=="__main__":
    main()
