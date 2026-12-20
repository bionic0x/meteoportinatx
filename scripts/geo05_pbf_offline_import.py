#!/usr/bin/env python3
"""Offline import of a separately acquired dated Geofabrik extract.

No network calls. A supplied SHA-256 pins bytes, not provider authenticity.
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from geo05_grandvalira_pbf_lifts import (
    NAME, BASE, BOUNDARY_BLOB, BOUNDARY_ID, BBOX, MAX_PBF,
    boundary, verify, read_pbf, classify,
)


def bounded(path, limit):
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    if not raw or len(raw)>limit:
        raise ValueError("Empty or oversized input: "+path.name)
    return raw


def import_extract(pbf, checksum, geo, expected_sha256, out):
    # A fresh destination prevents stale topology from masquerading as success.
    out.mkdir(parents=True, exist_ok=False)
    receipt={
        "schema":"geo05-grandvalira-pbf-offline/1",
        "operational":False,
        "status":"UNKNOWN",
        "acquisition_mode":"LOCAL_OFFLINE",
        "source_url_declared":BASE+NAME,
        "provider_authenticity_verified":False,
        "expected_sha256":expected_sha256,
        "source_sha256":None,
        "boundary_git_blob":BOUNDARY_BLOB,
        "boundary_osm_id":BOUNDARY_ID,
        "bbox":BBOX,
        "official_lift_inventory":None,
        "limitations":[
            "Supplied MD5 sidecar and SHA-256 identify bytes, not independently authenticated provider provenance.",
            "Snapshot date claimed by filename; preserve source header for review.",
            "Country extract may omit cross-border geometry.",
            "Candidate ways are not unique official installations.",
            "Exact shared OSM nodes are not permission to transfer or ski.",
            "No opening, hydraulic connection, direction or operational routing inferred.",
            "© OpenStreetMap contributors; ODbL; extract declared from Geofabrik."
        ]
    }
    try:
        if pbf.name!=NAME or checksum.name!=NAME+".md5":
            raise ValueError("Expected fixed dated extract and matching sidecar filenames")
        if not re.fullmatch(r"[0-9a-f]{64}",expected_sha256):
            raise ValueError("Expected SHA-256 must contain exactly 64 lowercase hex characters")
        ring=boundary(geo)
        raw=bounded(pbf,MAX_PBF)
        side=bounded(checksum,1024)
        sha=verify(raw,side)
        if sha!=expected_sha256:
            raise ValueError("Explicit SHA-256 pin mismatch")
        # Parse a verified copy, never reopen a potentially changed source.
        local=out/NAME
        local.write_bytes(raw)
        (out/(NAME+".md5")).write_bytes(side)
        receipt.update(source_sha256=sha,source_bytes=len(raw),
                       checksum_sha256=hashlib.sha256(side).hexdigest(),
                       byte_integrity_verified=True)
        ways,header=read_pbf(local)
        result=classify(ways,ring)
        receipt.update(pbf_header=header,summary=result["summary"],excluded=result["excluded"])
        result.update(schema="geo05-grandvalira-pbf-topology/1",operational=False,
                      source_sha256=sha,boundary_git_blob=BOUNDARY_BLOB,
                      acquisition_mode="LOCAL_OFFLINE",limitations=receipt["limitations"])
        (out/"topology.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
        receipt["status"]="CAPTURED_CANDIDATES" if result["summary"]["lift_ways"] and result["summary"]["piste_ways"] else "UNKNOWN_INSUFFICIENT_GEOMETRY"
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,ImportError) as exc:
        receipt.update(error=type(exc).__name__,reason=str(exc)[:300])
    receipt["imported_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pbf",type=Path,required=True)
    p.add_argument("--checksum",type=Path,required=True)
    p.add_argument("--boundary",type=Path,required=True)
    p.add_argument("--expected-sha256",required=True)
    p.add_argument("--out-dir",type=Path,required=True)
    a=p.parse_args()
    d=import_extract(a.pbf,a.checksum,a.boundary,a.expected_sha256,a.out_dir)
    print(json.dumps(d,ensure_ascii=False))
    return 0 if d["status"]=="CAPTURED_CANDIDATES" else 2


if __name__=="__main__":
    raise SystemExit(main())
