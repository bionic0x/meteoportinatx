#!/usr/bin/env python3
"""Strict prospective/retrospective paired common-support skill gate, no assumed truth."""
import math
from geo_obs_spatial_operator import utc,is_sha

def score(rows,*,minimum_coverage=.8):
    seen=set();valid=[];reasons={}
    for r in rows:
        key=(r["event"],r["station"],r["variable"],r["valid_utc"])
        if key in seen:raise ValueError("duplicate observation")
        seen.add(key);reason=None
        if not all(is_sha(r.get(k)) for k in ("forcing_sha256","initial_sha256","prediction_sha256","observation_sha256","protocol_sha256")):reason="MISSING_LINEAGE"
        elif not utc(r["initial_utc"])<=utc(r["freeze_utc"])<utc(r["valid_utc"])<=utc(r["obs_available_utc"]):reason="TEMPORAL_LEAKAGE_OR_UNKNOWN"
        elif r.get("support")!="POINT_MATCHED" or r.get("qc")!="PASS" or r.get("split")!="HOLDOUT":reason="SUPPORT_QC_OR_SPLIT"
        elif not all(type(r.get(k)) in (int,float) and math.isfinite(r[k]) for k in ("observed","h11","persistence","h10")):reason="MISSING_COMMON_SUPPORT"
        if reason:reasons[reason]=reasons.get(reason,0)+1
        else:valid.append(r)
    coverage=len(valid)/len(rows) if rows else 0.
    def metrics(v):
        return {k:{"mae":sum(abs(x[k]-x["observed"]) for x in v)/len(v),"bias":sum(x[k]-x["observed"] for x in v)/len(v)} for k in ("h11","persistence","h10")}
    # Units cannot be pooled; each station/event/variable evaluated separately.
    groups={}
    for r in valid:groups.setdefault((r["event"],r["station"],r["variable"]),[]).append(r)
    return {"eligible":len(valid),"attempted":len(rows),"coverage":coverage,"rejections":reasons,
        "groups":[{"event":k[0],"station":k[1],"variable":k[2],"count":len(v),"metrics":metrics(v)} for k,v in sorted(groups.items())],
        "status":"DESCRIPTIVE_ONLY" if coverage>=minimum_coverage and groups else "UNKNOWN","physical_validation":False,"promotion":False}

def self_test():
    assert score([])["status"]=="UNKNOWN"
    row={"event":"e","station":"s","variable":"SWE","valid_utc":"2020-02-01T12:00:00Z","initial_utc":"2020-02-01T00:00:00Z","freeze_utc":"2020-02-01T06:00:00Z","obs_available_utc":"2020-02-02T00:00:00Z","support":"POINT_MATCHED","qc":"PASS","split":"HOLDOUT","observed":100,"h11":101,"persistence":103,"h10":102}
    row.update({k:"a"*64 for k in ("forcing_sha256","initial_sha256","prediction_sha256","observation_sha256","protocol_sha256")})
    assert score([row])["groups"][0]["metrics"]["h11"]["mae"]==1
    assert score([{**row,"freeze_utc":row["valid_utc"]}])["status"]=="UNKNOWN"
