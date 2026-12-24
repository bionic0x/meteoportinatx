#!/usr/bin/env python3
"""RC2-A/B: refresh an experimental preview from a persistent private seed."""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alp_dashboard import forecast_snapshot
from alp_dynamic import align
from alp_microclimate import excluded
from alp_release import digest, inspect, restore
from alp_validation import archive, private_root, verify_objects

ROOT=Path(__file__).resolve().parents[1]
DOMAINS=("masella","la-molina")


def utc(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None:
        raise ValueError("timezone required")
    return d.astimezone(timezone.utc)


def fresh(f,now):
    generated=utc(f["generated_at"])
    if not generated<=now<=generated+timedelta(hours=6):
        raise ValueError("expired/future generation")
    if utc(f["last_hour_utc"])<=now:
        raise ValueError("expired forecast horizon")
    def current(m):
        issue,capture,download=map(utc,(m["cycle"],m["capture"],m["downloaded_at"]))
        return issue<=capture<=download<=generated and now-issue<=timedelta(hours=36) and now-download<=timedelta(hours=12)
    profiles=[m for m in f["profiles"] if current(m)]
    ensembles=[m for m in f["ensembles"] if current(m)]
    if not all(any(any(w["blocks"] and w["blocks"][0]["known_hours"]==24
                       for w in m["stations"].get(d,[])) for m in profiles) for d in DOMAINS):
        raise ValueError("missing first-block profile coverage")
    for d in ("masella","la_molina"):
        for level in ("base","upper"):
            if not any((p:=m["points"].get(d+":"+level)) and p["blocks"] and
                       p["blocks"][0]["complete_members"]>=10 for m in ensembles):
                raise ValueError("missing first-block ensemble coverage")
    return {"generated_at":f["generated_at"],"checked_at":now.isoformat(),
            "profile_models":[m["model"] for m in profiles],"ensemble_models":[m["model"] for m in ensembles],
            "profile_models_with_first_block_coverage":[m["model"] for m in profiles
                if all(any(w["blocks"] and w["blocks"][0]["known_hours"]==24
                           for w in m["stations"].get(domain,[])) for domain in DOMAINS)],
            "vertical_quality":[{"model":m["model"],"stations":m.get("vertical_quality",{})}
                                for m in profiles],
            "excluded_profile_models":[*f.get("excluded_profile_models",[]),
                *(excluded(m["model"],m["cycle"],{"status":"STALE","reason":"TOO_OLD_AT_RELEASE_CHECK"})
                  for m in f["profiles"] if not current(m))],
            "operational_release_ready":False}


def pack(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,value in sorted(files.items()):
            info=zipfile.ZipInfo("site/"+name,date_time=(1980,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,value)
    return out.getvalue()


def terrain_inputs(raw,expected,base):
    if digest(raw)!=expected:
        raise ValueError("terrain archive digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if set(z.namelist())!={"terrain.json","topology.json"} or len(z.namelist())!=2 or sum(x.file_size for x in z.infolist())>64*1024*1024 or z.testzip() is not None:
            raise ValueError("invalid terrain archive")
        t,o=(z.read(k) for k in ("terrain.json","topology.json"))
    if digest(t)!=base["source_sha256"]["terrain"] or digest(o)!=base["source_sha256"]["topology"]:
        raise ValueError("terrain seed lineage mismatch")
    return t,o


def run(script,*args):
    subprocess.run([sys.executable,str(ROOT/"scripts"/script),*map(str,args)],check=True)



def select_eligible_archive(root, repo, token, probe, limit=5):
    """Select an independently verified capture without ever combining indexes.

    The probe must enforce model coverage, lineage and freshness before return.
    Failure to find a suitable capture is fatal and creates no success receipt.
    """
    import nwp_archivo_release as nwp

    if not repo or not token:
        raise PermissionError("GitHub repository/token required for private NWP recovery")
    if type(limit) is not int or not 1 <= limit <= 5:
        raise ValueError("invalid capture search limit")
    captures, _incomplete = nwp.listar(repo, token)
    attempts = []
    for c in reversed(captures[-limit:]):
        mark = c["marca"]
        archive_dir = root / mark / "archive"
        archive_dir.mkdir(parents=True, exist_ok=False)
        try:
            status = nwp.recuperar(repo, archive_dir, token, marca=mark)
            if (status["recuperadas"] != [mark] or status["rechazadas"]
                    or status["conflictos"] or not status["ficheros_nuevos"]):
                attempts.append({"capture": mark, "status": "REJECTED_INTEGRITY_OR_EMPTY"})
                continue
            outcome = probe(archive_dir)
            if outcome is None:
                attempts.append({"capture": mark, "status": "REJECTED_NO_COVERAGE"})
                continue
        except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
            attempts.append({"capture": mark, "status": "REJECTED_PROBE",
                             "error_type": type(exc).__name__})
            continue
        attempts.append({"capture": mark, "status": "ACCEPTED"})
        return archive_dir, mark, outcome, attempts
    raise ValueError("no coherent, fresh, complete NWP capture among "
                     + str(len(attempts)) + " isolated candidates; "
                     + json.dumps(attempts, separators=(",", ":")))


def refresh(base_zip,base_sha,terrain_zip,terrain_sha,store,source_archive=None):
    store=private_root(store)
    old=base_zip.read_bytes()
    files,_=inspect(old,base_sha)
    data=json.loads(files["alp-data.json"])
    terrain_raw=terrain_zip.read_bytes()
    t,o=terrain_inputs(terrain_raw,terrain_sha,data)
    archive(store,old)
    archive(store,terrain_raw)
    with tempfile.TemporaryDirectory(prefix="alp-refresh-") as tmp:
        tmp=Path(tmp)
        terrain,topo=tmp/"terrain.json",tmp/"topology.json"
        terrain.write_bytes(t)
        topo.write_bytes(o)
        capture_mark = None
        attempts = []
        def check_candidate(archive_dir):
            # Candidate-local paths prevent digest conflicts across captures.
            micro, forecast = archive_dir.parent/"microclimate.json", archive_dir.parent/"forecast.json"
            run("alp_microclimate.py","--terrain",terrain,"--topology",topo,
                "--archive",archive_dir,"--out",micro)
            run("alp_forecast.py","--archive",archive_dir,"--microclimate",micro,
                "--out",forecast)
            mr, fr = micro.read_bytes(), forecast.read_bytes()
            candidate = forecast_snapshot(fr,mr,t,o)
            accepted = fresh(candidate,datetime.now(timezone.utc))
            return mr, fr, candidate, accepted
        if source_archive is None:
            source, capture_mark, verified, attempts = select_eligible_archive(
                tmp/"candidates", os.environ.get("GITHUB_REPOSITORY"),
                os.environ.get("GITHUB_TOKEN"), check_candidate)
            mr, fr, f, report = verified
        else:
            source = source_archive
            mr, fr, f, report = check_candidate(source)
        # Preserve exact indexed NWP inputs privately, not in the web site.
        indices=list((source/"indice").glob("*.json"))
        if len(indices)!=1:
            raise ValueError("one capture required")
        idx=indices[0].read_bytes()
        objects={}
        for rel,h in json.loads(idx)["ficheros"].items():
            p=(source/rel).resolve()
            if source.resolve() not in p.parents:
                raise ValueError("unsafe index path")
            raw=p.read_bytes()
            if digest(raw)!=h:
                raise ValueError("source index digest mismatch")
            objects[rel]=archive(store,raw)
        data["nwp_snapshot"]=f
        data["tariff_snapshot"]=json.loads((ROOT/"docs/datos/alp/tariffs-20261217.json").read_bytes())
        data["source_sha256"].update(forecast=digest(fr),microclimate=digest(mr))
        files["alp-data.json"]=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        files["alp-dynamic.json"]=json.dumps(align({"mesh":files["alp-mesh.json"],"micro":mr,"forecast":fr,"topology":o}),allow_nan=False,separators=(",",":")).encode()
        files["index.html"]=(ROOT/"src/alp_lab.html").read_bytes()
        files["alp_3d.js"]=(ROOT/"src/alp_3d.js").read_bytes()
        new=pack(files)
        h=digest(new)
        inspect(new,h)
        archive(store,new)
        receipt={"schema":"alp-private-refresh/1","preview_sha256":h,"base_sha256":base_sha,
                 "terrain_zip_sha256":terrain_sha,"microclimate_sha256":archive(store,mr),
                 "forecast_sha256":archive(store,fr),"nwp_index_sha256":archive(store,idx),
                 "nwp_objects":objects,"freshness":report,
                 "capture_selection":{"selected":capture_mark,"attempts":attempts,
                     "mode":"verified_single_capture" if capture_mark else "provided_archive"},
                 "scope":"experimental; historical operator/snowmaking layers unchanged"}
        receipt_hash=archive(store,json.dumps(receipt,sort_keys=True,allow_nan=False).encode())
        # Immutable receipt; no mutable public pointer or deployment.
        return {**receipt,"receipt_sha256":receipt_hash,"store_integrity":verify_objects(store)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("refresh")
    for k in ("base","terrain","store"):
        a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--base-sha",required=True)
    a.add_argument("--terrain-sha",required=True)
    a.add_argument("--archive",type=Path)
    a.add_argument("--receipt",type=Path,required=True)
    r=sub.add_parser("restore")
    r.add_argument("--store",type=Path,required=True)
    r.add_argument("--sha256",required=True)
    r.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.cmd=="restore":
        h=a.sha256
        if len(h)!=64 or any(c not in "0123456789abcdef" for c in h):
            raise ValueError("invalid digest")
        result=restore(private_root(a.store)/"objects"/h[:2]/h,h,a.out)
    else:
        result=refresh(a.base,a.base_sha,a.terrain,a.terrain_sha,a.store,a.archive)
        a.receipt.parent.mkdir(parents=True,exist_ok=True)
        a.receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,allow_nan=False))


if __name__=="__main__":
    main()
