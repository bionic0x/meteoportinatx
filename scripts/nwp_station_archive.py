#!/usr/bin/env python3
"""A1 experimental immutable-by-policy release archive and independent restore.

Only public licensed NWP inputs, station metadata already in repo, derived values
and receipts. No private state, credentials or DEM tiles. Licensed MF reference subsets only.
No formal ledger, matching, skill claim or campaign activation.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

import nwp_station_probe as p
import nwp_station_residual as r
import nwp_archivo_release as arc
import a1_references as refs

KIND = "A1_EXPERIMENTAL_NWP_ARCHIVE"
ATTRIBUTION = "Open-Meteo (https://open-meteo.com/), CC BY 4.0; ECMWF, DWD, Météo-France. Derived terrain: Copernicus GLO-30, DLR/Airbus DS, EU/ESA."
ID_RE = re.compile(r"[0-9]{1,20}-[0-9]{1,5}")
SHA_RE = re.compile(r"[0-9a-f]{64}")
TAG_RE = re.compile(r"archivo-a1-\d{4}-\d{2}")
CODE_FILES = ("scripts/nwp_station_probe.py", "scripts/nwp_station_residual.py",
              "scripts/nwp_station_archive.py", "scripts/nwp_capture.py",
              "scripts/nwp_archivo_release.py", "scripts/build_orografia_pirineo.py",
              "scripts/build_relieve_residual.py", "src/relieve_prevision.py",
              "src/pirineo_orografia.py", "scripts/a1_references.py")
MAX_JSON = 8_000_000


def dump(path, obj):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def check_id(value):
    if not ID_RE.fullmatch(value):
        raise ValueError("invalid capture id")
    return value


def check_sha(value):
    if not SHA_RE.fullmatch(value):
        raise ValueError("invalid SHA-256")
    return value


def outvar(name, value):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"{name}={value}\n")


def read(path):
    if path.is_symlink() or path.stat().st_size > MAX_JSON:
        raise ValueError("invalid evidence file")
    return json.loads(path.read_bytes())


def check_original(path, expected):
    if path.is_symlink() or path.stat().st_size > MAX_JSON or p.sha256(path.read_bytes()) != check_sha(expected):
        raise ValueError("original missing or digest mismatch")


def validate_capture(root):
    root = Path(root)
    idxs = list((root/"indice").glob("*.json"))
    if len(idxs) != 1:
        raise ValueError("expected one capture index")
    idx = read(idxs[0])
    if idx["kind"] != KIND or idx["campaign_started"] or idx["ledger_records"] != 0:
        raise ValueError("not experimental capture")
    check_id(idx["capture_id"])
    if idxs[0].stem != idx["capture_id"]:
        raise ValueError("index identity mismatch")
    for path, digest in idx["configuration_sha256"].items():
        if path not in ("catalog.json", "mf-receipt.json"):
            raise ValueError("unexpected configuration path")
        check_original(root/path,digest)
    if set(idx["configuration_sha256"]) != {"catalog.json","mf-receipt.json"}:
        raise ValueError("missing configuration")
    aligned = root/"aligned"
    receipt = read(aligned/"receipt.json")
    if receipt["kind"] != "A1_EXPERIMENTAL_NWP_PROBE" or not receipt["private_originals_retained"] or receipt["campaign_started"]:
        raise ValueError("invalid aligned receipt")
    stations = {s["station_id"]:s for s in read(root/"catalog.json")["stations"]}
    if "references_sha256" in idx:
        check_original(root/"references.json",idx["references_sha256"])
        refs.validate(read(root/"references.json"),[stations[sid] for sid in p.STATIONS],receipt["as_of"])
    n = pairs = 0
    for model, m in receipt["models"].items():
        if model not in p.MODELS:
            raise ValueError("unexpected model")
        if m["status"] == "CAPTURED_EXPERIMENTAL":
            check_original(aligned/f"{model}-metadata.json",m["metadata_sha256"])
        for sid, row in m["station_pairs"].items():
            if sid not in p.STATIONS:
                raise ValueError("unexpected station")
            if row["status"] != "CAPTURED_EXPERIMENTAL":
                continue
            parsed=[]
            run=p.datetime.fromisoformat(m["run_requested_at"].replace("Z","+00:00"))
            cut=p.datetime.fromisoformat(row["cutoff_at"].replace("Z","+00:00"))
            for variant in p.VARIANTS:
                path=aligned/f"{model}-{sid}-{variant}.json"
                check_original(path,row["responses"][variant]["sha256"])
                parsed.append(p.parse_response(path.read_bytes(),stations[sid],run,variant))
            summary, records=p.pair_summary(*parsed,cut,stations[sid])
            if summary["common_future_windows"] != row["common_future_windows"] or records != read(aligned/f"{model}-{sid}-paired.json"):
                raise ValueError("paired values do not reproduce")
            n+=len(records)
            pairs+=1
    corrections=0
    residual=root/"residual"
    rr=read(residual/"receipt.json")
    if rr["kind"]=="A1_EXPERIMENTAL_RESIDUAL_PROBE":
        check_original(residual/"metadata.json",rr["metadata_sha256"])
        check_original(residual/"grid.json",rr["grid"]["sha256"])
        check_original(residual/"terrain-tables.json",rr["table_sha256"])
        for sid,row in rr["stations"].items():
            if row["status"]!="CAPTURED_EXPERIMENTAL":
                continue
            check_original(residual/f"{sid}-raw.json",row["raw_sha256"])
            check_original(residual/f"{sid}-downscaled.json",row["downscaled_sha256"])
            vals=read(residual/f"{sid}-variants.json")
            good=[v for v in vals if v.get("correction_status")=="EXPERIMENTAL_C" and p.finite(v.get("system_experimental_c"))]
            if len(good)!=row["correction_counts"].get("EXPERIMENTAL_C",0):
                raise ValueError("correction count mismatch")
            corrections+=len(good)
    elif rr["kind"]!="A1_RESIDUAL_UNAVAILABLE":
        raise ValueError("unexpected residual receipt")
    return {"capture_id":idx["capture_id"],"model_station_pairs":pairs,
            "future_variant_windows":n,"corrected_rr_windows":corrections,
            "campaign_started":False,"ledger_records":0}


def capture(capture_id, code_sha, out):
    check_id(capture_id)
    if not re.fullmatch(r"[0-9a-f]{40}",code_sha):
        raise ValueError("invalid code commit")
    out=Path(out).resolve()
    if out.exists() or out.is_relative_to(p.ROOT.resolve()):
        raise ValueError("new output outside checkout required")
    with tempfile.TemporaryDirectory(prefix="a1-capture-") as tmp:
        tmp=Path(tmp)
        root=tmp/"archive";root.mkdir()
        (root/"indice").mkdir()
        started=p.iso(p.clock())
        reference=refs.freeze(os.environ.get("GITHUB_REPOSITORY","bionic0x/meteoportinatx"),os.environ.get("GITHUB_TOKEN"),p.select_stations())
        dump(root/"references.json",reference)
        p.capture(private_dir=root/"aligned")
        stage=tmp/"terrain";stage.mkdir()
        residual=root/"residual";residual.mkdir()
        try:
            r.experiment(stage,retain=True)
        except Exception as exc:
            dump(residual/"receipt.json",{"kind":"A1_RESIDUAL_UNAVAILABLE","error_type":type(exc).__name__,"campaign_started":False})
        # The four pinned GLO-30 tiles are reproducible via hashes and URLs, not uploaded.
        for f in stage.glob("*.json"):
            if f.is_symlink() or f.stat().st_size>MAX_JSON:
                raise ValueError("invalid residual file")
            if f.name=="receipt.json" and (residual/f.name).exists():
                continue
            shutil.copyfile(f,residual/f.name)
        if not (residual/"receipt.json").exists():
            raise ValueError("missing residual receipt")
        shutil.copyfile(p.ROOT/p.CATALOG,root/"catalog.json")
        shutil.copyfile(p.ROOT/p.RECEIPT,root/"mf-receipt.json")
        idx={"kind":KIND,"capture_id":capture_id,"captura_utc":started,
             "completed_at":p.iso(p.clock()),"code_commit":code_sha,
             "code_sha256":{f:p.sha256((p.ROOT/f).read_bytes()) for f in CODE_FILES},
             "configuration_sha256":{f:p.sha256((root/f).read_bytes()) for f in ("catalog.json","mf-receipt.json")},
             "attribution":ATTRIBUTION+"; "+refs.LICENSE,"references_sha256":p.sha256((root/"references.json").read_bytes()),"campaign_started":False,"ledger_records":0}
        dump(root/"indice"/f"{capture_id}.json",idx)
        summary=validate_capture(root)
        tar,man=arc.empaquetar(root,out)
        m=json.loads(man.read_bytes())
        m.update(kind=KIND,source="Open-Meteo Single Runs / A1",clase="EXPERIMENTAL_ONLY",
                 attribution=ATTRIBUTION,code_commit=code_sha,summary=summary,
                 tag="archivo-a1-"+started[:7])
        man.write_text(json.dumps(m,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
        if arc.verificar(tar,man):
            raise ValueError("local package integrity failure")
        digest=p.sha256(man.read_bytes())
        outvar("manifest_sha",digest)
        outvar("capture_id",capture_id)
        outvar("tag",m["tag"])
        print(json.dumps({**summary,"tag":m["tag"],"manifest_sha256":digest,"package_bytes":tar.stat().st_size,"reference_status":reference["status"],"reference_count":sum(len(v) for v in reference["references"].values())}))


def local_package(folder, capture_id, expected):
    check_id(capture_id);check_sha(expected)
    folder=Path(folder)
    man=folder/f"captura-{capture_id}.manifest.json"
    if p.sha256(man.read_bytes())!=expected:
        raise ValueError("manifest hash mismatch")
    m=read(man)
    if m["kind"]!=KIND or m["marca"]!=capture_id or not TAG_RE.fullmatch(m["tag"]):
        raise ValueError("invalid A1 manifest")
    tar=folder/f"captura-{capture_id}.tar.gz"
    if m["tar"]!=tar.name or arc.verificar(tar,man):
        raise ValueError("package hash mismatch")
    return tar,man,m


def ensure_release(repo, tag, token, http=arc._http):
    if not TAG_RE.fullmatch(tag):
        raise ValueError("invalid tag")
    url=f"{arc.API}/repos/{repo}/releases/tags/{tag}"
    st,rel=http("GET",url,token)
    if st==200:
        return rel
    if st!=404:
        raise RuntimeError(f"release lookup HTTP {st}")
    body=json.dumps({"tag_name":tag,"name":f"Archivo A1 experimental {tag[-7:]}",
                     "prerelease":True,"make_latest":"false",
                     "body":ATTRIBUTION+" Experimental research captures; not an official forecast, warning or validated skill. Tar and SHA-256 manifest per capture. No private data."}).encode()
    st,rel=http("POST",f"{arc.API}/repos/{repo}/releases",token,body)
    if st not in (200,201):
        raise RuntimeError(f"release create HTTP {st}")
    return rel


def publish(folder,repo,capture_id,expected,token,http=arc._http,bajar=arc._bajar):
    tar,man,m=local_package(folder,capture_id,expected)
    rel=ensure_release(repo,m["tag"],token,http)
    assets={a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{repo}/releases/{rel['id']}/assets",token,"list A1 assets")}
    for f in (tar,man):
        data=f.read_bytes();digest=p.sha256(data)
        if f.name in assets:
            # Missing provider digest is NOT a reason to silently accept an existing file.
            existing=assets[f.name]
            got=(existing.get("digest") or "").removeprefix("sha256:") or p.sha256(bajar(existing,token))
            if got!=digest:
                raise arc.Conflict(f"immutable capture conflict: {f.name}")
            continue
        url=f"{arc.UPLOADS}/repos/{repo}/releases/{rel['id']}/assets?"+arc.urllib.parse.urlencode({"name":f.name})
        st,resp=http("POST",url,token,data,"application/gzip" if f==tar else "application/json")
        if st not in (200,201):
            raise RuntimeError(f"asset upload HTTP {st}")
        got=(resp.get("digest") or "").removeprefix("sha256:")
        if got and got!=digest:
            raise ValueError("remote digest mismatch")
    print(json.dumps({"tag":m["tag"],"capture_id":capture_id,"manifest_sha256":expected,"published":True}))


def restore(repo,tag,capture_id,expected,dest,token,http=arc._http,bajar=arc._bajar):
    check_id(capture_id);check_sha(expected)
    if not TAG_RE.fullmatch(tag):
        raise ValueError("invalid tag")
    dest=Path(dest).resolve()
    if dest.exists() or dest.is_relative_to(p.ROOT.resolve()):
        raise ValueError("new restore directory outside checkout required")
    st,rel=http("GET",f"{arc.API}/repos/{repo}/releases/tags/{tag}",token)
    if st!=200:
        raise RuntimeError(f"archive lookup HTTP {st}")
    assets={a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{repo}/releases/{rel['id']}/assets",token,"list A1 assets")}
    man=bajar(assets[f"captura-{capture_id}.manifest.json"],token)
    if p.sha256(man)!=expected:
        raise ValueError("remote manifest hash mismatch")
    m=json.loads(man)
    if m["kind"]!=KIND or m["marca"]!=capture_id or m["tag"]!=tag or m["tar"]!=f"captura-{capture_id}.tar.gz":
        raise ValueError("remote manifest identity mismatch")
    tar=bajar(assets[m["tar"]],token)
    if arc.verificar_bytes(tar,m):
        raise ValueError("remote tar integrity failure")
    result=arc.extraer(tar,m,dest)
    if result["errores"] or result["conflictos"] or result["nuevos"]!=len(m["ficheros"]):
        raise ValueError("incomplete restoration")
    summary=validate_capture(dest)
    if summary!=m["summary"]:
        raise ValueError("restored summary mismatch")
    print(json.dumps({**summary,"tag":tag,"manifest_sha256":expected,"restored_identical":True,
                      "restored_files":result["nuevos"],"same_provider_backup":True}))
    return 0 if summary["future_variant_windows"]>0 else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    c=sub.add_parser("capture")
    c.add_argument("--id",required=True);c.add_argument("--code-sha",required=True);c.add_argument("--out",required=True,type=Path)
    for name in ("publish","restore"):
        s=sub.add_parser(name);s.add_argument("--repo",required=True);s.add_argument("--id",required=True);s.add_argument("--manifest-sha",required=True)
        if name=="publish":
            s.add_argument("--dir",required=True,type=Path)
        else:
            s.add_argument("--tag",required=True);s.add_argument("--dest",required=True,type=Path)
    a=parser.parse_args()
    if a.cmd=="capture":
        capture(a.id,a.code_sha,a.out);return 0
    token=os.environ.get("GITHUB_TOKEN")
    if a.cmd=="publish":
        if not token:
            raise ValueError("missing release token")
        publish(a.dir,a.repo,a.id,a.manifest_sha,token);return 0
    return restore(a.repo,a.tag,a.id,a.manifest_sha,a.dest,token)


if __name__=="__main__":
    raise SystemExit(main())
