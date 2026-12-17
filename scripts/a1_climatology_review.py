#!/usr/bin/env python3
"""Preserve the exact blocked #232 historical artifact; never approve changed data."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

import a1_climatology as clim
import nwp_archivo_release as arc

CID = "50040162781-1"
MANIFEST_SHA = "5a595313f187c5e1c92a04341712a807211519f5b1857b679165663d9f3967fa"
TAG = "archivo-a1-climatologia-candidata-2026-12"
TAR = f"captura-{CID}.tar.gz"
MAN = f"captura-{CID}.manifest.json"
AUDIT = f"captura-{CID}.review-v1.json"
KIND = "A1_CLIMATOLOGY_VERSION_REVIEW"


def evaluate(report, provenance):
    if report["kind"] != clim.KIND or report["operational_reference"]:
        raise ValueError("not a historical candidate")
    sources = {}
    for name in clim.FILES:
        s = provenance["sources"][name]
        if s["status"] != "CAPTURED":
            raise ValueError("incomplete historical source")
        actual, expected = s["source_sha256"], s["expected_geo07_sha256"]
        if bool(actual == expected) != s["matches_geo07"]:
            raise ValueError("inconsistent source version")
        sources[name] = {"expected_sha256": expected, "actual_sha256": actual,
                         "status": "MATCH" if actual == expected else "VERSION_CHANGED",
                         "selected_rows": s["selected_rows"],
                         "subset_sha256": s["subset_sha256"]}
    per = {}
    seen = set()
    for b in report["bins"]:
        key = (b["station_id"], b["variable"], b["label_month"], b["label_hour_utc"])
        if key in seen:
            raise ValueError("duplicate bin")
        seen.add(key)
        years = b["yearly"]
        if set(years) != {str(y) for y in clim.YEARS}:
            raise ValueError("incomplete annual coverage")
        n = 0
        for y in years.values():
            if not 0 <= y["n"] <= y["expected"] or y["expected"] not in (28,29,30,31):
                raise ValueError("bad coverage denominator")
            qualified = 5*y["n"] >= 4*y["expected"]
            if qualified != y["qualified"]:
                raise ValueError("coverage inconsistency")
            n += qualified
        if n != b["qualified_years"]:
            raise ValueError("qualified year count mismatch")
        k = b["station_id"] + "/" + b["variable"]
        d = per.setdefault(k, {"bins":0,"at_least_5_years":0,"at_least_8_years":0,"all_10_years":0})
        d["bins"] += 1
        for threshold, field in ((5,"at_least_5_years"),(8,"at_least_8_years"),(10,"all_10_years")):
            d[field] += n >= threshold
    total = {k:sum(v[k] for v in per.values()) for k in ("bins","at_least_5_years","at_least_8_years","all_10_years")}
    changed = [name for name,s in sources.items() if s["status"] == "VERSION_CHANGED"]
    return {"kind":KIND,"source_capture_id":CID,"source_manifest_sha256":MANIFEST_SHA,
            "period":"2015-2024","source_versions":sources,"changed_sources":changed,
            "coverage":total,"coverage_by_station_variable":per,
            "status":"BLOCKED_SOURCE_VERSION" if changed else "REVIEW_REQUIRED",
            "semantic_version_diff":"UNKNOWN_OLD_ORIGINAL_BYTES_UNAVAILABLE",
            "homogeneity_verified":False,"operational_reference":False,
            "approved_bins":0,"campaign_started":False,
            "note":"Coverage only; original candidate unchanged. No source approval or operational baseline."}


def inspect(folder):
    folder=Path(folder)
    with tempfile.TemporaryDirectory(prefix="a1-review-") as tmp:
        dest=Path(tmp)/"restored"
        if clim.restore(folder,CID,MANIFEST_SHA,dest):
            raise ValueError("historical candidate restore failed")
        report=json.loads((dest/"climatology.json").read_bytes())
        provenance=json.loads((dest/"provenance.json").read_bytes())
        return evaluate(report,provenance)


def review(folder):
    result=inspect(folder)
    out=Path(folder)/AUDIT
    raw=(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2)+"\n").encode()
    if out.exists() and out.read_bytes()!=raw:
        raise ValueError("review conflict")
    if not out.exists():
        with out.open("xb") as f:
            f.write(raw)
    digest=arc.sha256(raw)
    print(json.dumps({**result,"audit_sha256":digest},ensure_ascii=False,sort_keys=True))
    clim.archive.outvar("audit_sha",digest)


def release(repo,token,create=False,http=arc._http):
    st,rel=http("GET",f"{arc.API}/repos/{repo}/releases/tags/{TAG}",token)
    if st==404 and create:
        body=json.dumps({"tag_name":TAG,"name":"A1 historical climatology — blocked candidate evidence",
                         "prerelease":True,"make_latest":"false",
                         "body":"Météo-France HOR, Licence Ouverte 2.0. Selected historical source fields and candidate statistics. BLOCKED_SOURCE_VERSION; no operational reference, no forecast, no scientific skill claim."}).encode()
        st,rel=http("POST",f"{arc.API}/repos/{repo}/releases",token,body)
    if st not in (200,201):
        raise RuntimeError(f"release HTTP {st}")
    return rel


def assets(repo,rel,token,http):
    return {a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{repo}/releases/{rel['id']}/assets",token,"list historical candidate")}


def check_review(folder,expected):
    clim.archive.check_sha(expected)
    folder=Path(folder)
    raw=(folder/AUDIT).read_bytes()
    if arc.sha256(raw)!=expected or json.loads(raw)!=inspect(folder):
        raise ValueError("audit not reproducible")


def publish(folder,repo,token,expected,http=arc._http,bajar=arc._bajar):
    if not token:
        raise ValueError("missing write token")
    check_review(folder,expected)
    rel=release(repo,token,True,http)
    existing=assets(repo,rel,token,http)
    for name in (TAR,AUDIT,MAN):
        raw=(Path(folder)/name).read_bytes()
        digest=arc.sha256(raw)
        if name in existing:
            a=existing[name]
            got=(a.get("digest") or "").removeprefix("sha256:") or arc.sha256(bajar(a,token))
            if got!=digest:
                raise arc.Conflict("immutable historical candidate conflict")
            continue
        url=f"{arc.UPLOADS}/repos/{repo}/releases/{rel['id']}/assets?"+arc.urllib.parse.urlencode({"name":name})
        st,response=http("POST",url,token,raw,"application/gzip" if name==TAR else "application/json")
        if st not in (200,201) or (response.get("digest") and response["digest"]!="sha256:"+digest):
            raise ValueError("candidate publication failed")
    print(json.dumps({"published":True,"tag":TAG,"source_capture_id":CID,"audit_sha256":expected}))


def restore(repo,token,expected,dest,http=arc._http,bajar=arc._bajar):
    dest=Path(dest).resolve()
    if dest.exists() or dest.is_relative_to(clim.p.ROOT.resolve()):
        raise ValueError("new restore directory required")
    aa=assets(repo,release(repo,token,False,http),token,http)
    dest.mkdir()
    for name in (TAR,AUDIT,MAN):
        with (dest/name).open("xb") as f:
            f.write(bajar(aa[name],token))
    check_review(dest,expected)
    result=json.loads((dest/AUDIT).read_bytes())
    print(json.dumps({"restored_identical":True,"tag":TAG,"source_capture_id":CID,
                      "audit_sha256":expected,"coverage":result["coverage"],
                      "status":result["status"],"approved_bins":0,"operational_reference":False}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    r=sub.add_parser("review");r.add_argument("--dir",required=True,type=Path)
    for name in ("publish","restore"):
        s=sub.add_parser(name);s.add_argument("--repo",required=True);s.add_argument("--audit-sha",required=True)
        s.add_argument("--dir" if name=="publish" else "--dest",required=True,type=Path)
    a=parser.parse_args()
    if a.cmd=="review":
        review(a.dir)
    elif a.cmd=="publish":
        publish(a.dir,a.repo,os.environ.get("GITHUB_TOKEN"),a.audit_sha)
    else:
        restore(a.repo,os.environ.get("GITHUB_TOKEN"),a.audit_sha,a.dest)


if __name__=="__main__":
    main()
