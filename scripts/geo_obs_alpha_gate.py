#!/usr/bin/env python3
"""Explicit alpha acceptance snapshot: missing evidence cannot imply release permission."""
import argparse
import json
from pathlib import Path
from geo_obs_spatial_operator import canonical, sha

REQUIRED=("exact_head_ci","original_archive_readback","source_identity","timestamp_geometry",
          "native_support","units","masks_coverage","uncertainty","licence_review","real_acquisition","independent_raw_replay")
STREAMS=("STAC_METADATA","FSC_TCD_CLD_QA","SCL_NATIVE","NDSI","SAR_SWS_WDS","CMEMS_SST","H10_H11_SOO","ALBEDO","LST")


def evaluate(doc):
    if doc.get("schema")!="geo-obs-alpha-evidence/0.1" or doc.get("operational") is not False or doc.get("ledger_eligible") is not False:
        raise ValueError("research-only evidence required")
    if set(doc["streams"])!=set(STREAMS):
        raise ValueError("explicit complete stream inventory required")
    blockers={}
    for stream,row in doc["streams"].items():
        if type(row.get("advertised")) is not bool or set(row["gates"])!=set(REQUIRED):
            raise ValueError("explicit gate and stream scope required")
        if any(v not in ("PASS","PARTIAL","BLOCKED","NOT_APPLICABLE") for v in row["gates"].values()):
            raise ValueError("unknown gate status")
        # No N/A can silently waive criteria for an advertised diagnostic.
        missing=[k for k,v in row["gates"].items() if v!="PASS"]
        if row["advertised"] and missing:
            blockers[stream]=missing
    approved=doc.get("owner_approval") is True
    return {"schema":"geo-obs-alpha-decision/0.1","status":"NO_GO" if blockers or not approved else "ELIGIBLE_FOR_OWNER_RELEASE_REVIEW",
            "technical_evidence_snapshot":doc["snapshot_id"],"advertised_stream_blockers":blockers,
            "excluded_streams":[k for k,v in doc["streams"].items() if not v["advertised"]],
            "owner_approval":approved,"operational":False,"ledger_eligible":False,
            "tag_created":False,"deployment_authorized":False,"source_evidence_assertions_only":True}


def self_test():
    from copy import deepcopy
    f=Path(__file__).resolve().parents[1]/"docs/datos/geo-obs/alpha-evidence-cut-20261219.json"
    d=json.loads(f.read_bytes())
    r=evaluate(d);assert r["status"]=="NO_GO" and not r["owner_approval"]
    x=deepcopy(d);x["owner_approval"]=True
    assert evaluate(x)["status"]=="NO_GO"
    x["streams"].pop("NDSI")
    try:
        evaluate(x)
    except ValueError:
        pass
    else:
        raise AssertionError("missing stream accepted")
    print("Alpha fail-closed scope, approval and evidence gate PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--evidence",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not a.evidence or not a.out:
        p.error("evidence and new output required")
    raw=a.evidence.read_bytes();r=evaluate(json.loads(raw));r["evidence_bytes_sha256"]=sha(raw)
    r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print("Alpha",r["status"],"blocked advertised streams",len(r["advertised_stream_blockers"]))
    # Scientific gate must be able to archive a correct NO_GO decision.
    return 0


if __name__=="__main__":
    raise SystemExit(main())
