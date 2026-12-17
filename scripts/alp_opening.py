#!/usr/bin/env python3
"""ALP-05: conditional piste physical readiness; no opening probability or live status."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path


def finite(x):
    return type(x) in (int,float) and math.isfinite(x) and x >= 0


def timestamp(x):
    d=datetime.fromisoformat(x.replace("Z","+00:00"))
    if d.tzinfo is None:
        raise ValueError("timezone required")
    return d


def assess(row, rule, as_of):
    """Minimum depth at every reviewed segment, with same-time modeled inputs.
    The supplied rule is a hypothesis, never an operator safety threshold.
    """
    now=timestamp(as_of)
    if not finite(rule["min_depth_cm"]) or rule["min_depth_cm"]<=0:
        raise ValueError("positive hypothetical depth threshold required")
    checks={}
    segments=row.get("segments")
    # No interpolation across unobserved segments, no default width or zero snow.
    checks["terrain_review"]=row.get("geometry_reviewed") is True
    checks["segment_coverage"]=isinstance(segments,list) and bool(segments) and row.get("segment_inventory_complete") is True
    if checks["segment_coverage"]:
        ids=[s["id"] for s in segments]
        if len(set(ids))!=len(ids):
            raise ValueError("duplicate segment")
        checks["same_time_depth"]=all(finite(s.get("depth_cm")) and
            s.get("valid_at") is not None and timestamp(s["valid_at"])==now and
            s.get("basis") in ("measured","scenario_total_pack")
            for s in segments)
    else:
        checks["same_time_depth"]=False
    depth=min(s["depth_cm"] for s in segments) if checks["same_time_depth"] else None
    physical=("unknown" if not all(checks.values()) else
              "threshold_met" if depth>=rule["min_depth_cm"] else "threshold_not_met")
    # Operational prerequisites are independent, not inferred from depth.
    operational={k:row.get(k) is True for k in
                 ("continuity_reviewed","lift_access_reviewed","return_reviewed")}
    return {"physical_diagnostic":physical,"minimum_sample_depth_cm":depth,
            "physical_checks":checks,"operational_review_checks":operational,
            "opening_probability":None,"official_open_state":None,
            "authorized_route":False}


def build(topology,snow,as_of,rule,inputs=None):
    if topology.get("schema")!="alp-topology-candidates/1" or snow.get("schema")!="alp-snowmaking/1":
        raise ValueError("invalid input schema")
    timestamp(as_of)
    if not finite(rule["min_depth_cm"]) or rule["min_depth_cm"]<=0:
        raise ValueError("positive hypothetical depth threshold required")
    inputs=inputs or {}
    ways=topology["ways"]
    ids=[w["osm_id"] for w in ways]
    if len(set(ids))!=len(ids) or set(inputs)-set(ids):
        raise ValueError("duplicate or unknown piste")
    by_scenario={}
    for name,rows in snow["scenarios"].items():
        indexed={}
        for r in rows:
            oid=r["piste_osm_id"]
            if oid is None:
                continue
            if oid not in ids or oid in indexed:
                raise ValueError("invalid snowmaking join")
            indexed[oid]=r
        by_scenario[name]=indexed
    result=[]
    for w in ways:
        oid=w["osm_id"]
        report=assess(inputs.get(oid,{}),rule,as_of)
        evidence={}
        for name,index in by_scenario.items():
            r=index.get(oid)
            evidence[name]=None if r is None else {
                "mapped_guns":r["guns"],
                "known_hours_water_m3":r["known_hours_water_m3"],
                "missing_gun_hours":r["missing_gun_hours"],
                "full_horizon_water_m3":r["full_horizon_water_m3"]}
        result.append({"osm_id":oid,"name":w["name"],"domains":w["domains"],
                       "snowmaking_context":evidence,**report})
    return {"schema":"alp-opening-diagnostic/1","valid_at":as_of,
            "snowmaking_forecast_issued_at":snow["forecast_issued_at"],
            "rule":rule,"rule_status":"hypothesis_not_calibrated",
            "counts":dict(Counter(r["physical_diagnostic"] for r in result)),
            "pistes":result,"operational_graph_ready":False,
            "warning":"Snowmaking scenario is context only, not a contemporaneous total snowpack or opening forecast."}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("topology","snow","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--inputs",type=Path)
    p.add_argument("--as-of",required=True)
    p.add_argument("--min-depth-cm",type=float,required=True)
    a=p.parse_args(argv)
    sources={k:getattr(a,k).read_bytes() for k in ("topology","snow")}
    if a.inputs:
        sources["inputs"]=a.inputs.read_bytes()
    out=build(json.loads(sources["topology"]),json.loads(sources["snow"]),a.as_of,
              {"min_depth_cm":a.min_depth_cm},json.loads(sources["inputs"]) if a.inputs else None)
    out["source_sha256"]={k:hashlib.sha256(v).hexdigest() for k,v in sources.items()}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"counts":out["counts"],"piste_candidates":len(out["pistes"]),
                      "operational_graph_ready":out["operational_graph_ready"]}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
