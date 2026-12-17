#!/usr/bin/env python3
"""Offline restore of the frozen ALP research backup; no network or publication."""
import argparse
import hashlib
import io
import json
import shutil
import zipfile
from pathlib import Path

from alp_dashboard import bundle, report_snapshot

EXPECTED_SHA="8a3c2c16d764456c0c079d4fdf4fcccaba5c608ec73c478d05854f1c035904b9"
EXPECTED={
    "alp-terrain.zip":("terrain.json","topology.json"),
    "alp-snowmaking.zip":("snowmaking.json",),
    "alp-opening.zip":("opening.json",),
    "alp-wind.zip":("wind.json",),
    "alp-operator-evidence-fixed.zip":("manifest.json","masella.html","la-molina.html")
}


def restore(source, dest):
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED_SHA:
        raise ValueError("unexpected backup hash")
    if dest.exists():
        raise ValueError("refusing overwrite")
    data={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        manifest=json.loads(z.read("MANIFEST.json"))
        for item in manifest["artifacts"]:
            name=item["file"]
            content=z.read(name)
            if hashlib.sha256(content).hexdigest()!=item["sha256"] or len(content)!=item["bytes"]:
                raise ValueError("artifact hash or size mismatch")
            with zipfile.ZipFile(io.BytesIO(content)) as a:
                if a.testzip() is not None or sorted(a.namelist())!=sorted(item["members"]):
                    raise ValueError("artifact member mismatch")
                if name in EXPECTED:
                    data[name]={k:a.read(k) for k in EXPECTED[name]}
    if set(data)!=set(EXPECTED):
        raise ValueError("incomplete backup")
    dest.mkdir(parents=True)
    reports=dest/"private-reports"
    reports.mkdir()
    for k,v in data["alp-operator-evidence-fixed.zip"].items():
        (reports/k).write_bytes(v)
    inputs={"terrain":data["alp-terrain.zip"]["terrain.json"],
            "topology":data["alp-terrain.zip"]["topology.json"],
            "snow":data["alp-snowmaking.zip"]["snowmaking.json"],
            "opening":data["alp-opening.zip"]["opening.json"],
            "wind":data["alp-wind.zip"]["wind.json"]}
    result=bundle(inputs)
    result["operator_snapshot"]=report_snapshot(reports)
    site=dest/"site"
    site.mkdir()
    shutil.copyfile(Path(__file__).resolve().parents[1]/"src/alp_lab.html",site/"index.html")
    (site/"alp-data.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    return {"verified_artifacts":len(manifest["artifacts"]),"profiles":len(result["profiles"]),
            "site":str(site),"operational_release_ready":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("backup",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(restore(a.backup,a.out)))


if __name__=="__main__":
    main()
