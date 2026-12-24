#!/usr/bin/env python3
"""Spatial observation operator v0.1: same-support shadow diagnostics, never assimilation."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re

MAX_CELLS = 100000
SPECS = {
    "FSC_ON_GROUND_PCT": ("%",0.,100.,"ground_fraction"),
    "FSC_TOP_CANOPY_PCT": ("%",0.,100.,"top_of_canopy_fraction"),
    "NDSI_BOA": ("1",-1.,1.,"surface_reflectance_ratio"),
    "LST_SKIN_K": ("K",0.,None,"surface_skin_temperature"),
    "SST_FOUNDATION_DAILY_K": ("K",260.,320.,"daily_foundation_temperature"),
    "SAR_WET_SNOW_FRACTION_PCT": ("%",0.,100.,"sar_classified_wet_snow_fraction"),
    "ALBEDO_BROADBAND": ("1",0.,1.,"broadband_surface_albedo"),
}


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def is_sha(value):
    return isinstance(value,str) and re.fullmatch(r"[a-f0-9]{64}",value) is not None


def number(value):
    return type(value) in (int,float) and math.isfinite(value)


def utc(value):
    if not isinstance(value,str) or not value.endswith("Z") or "T" not in value:
        raise ValueError("explicit UTC required")
    return dt.datetime.fromisoformat(value[:-1]+"+00:00")


def text(value):
    return isinstance(value,str) and bool(value.strip())


def support(spec):
    if spec.get("schema")!="geo-obs-common-support/0.1" or not is_sha(spec.get("geometry_sha256")):
        raise ValueError("unverified geometry identity")
    if not text(spec.get("grid_id")) or not text(spec.get("crs")):
        raise ValueError("missing grid identity")
    cells=spec["cells"]
    if not isinstance(cells,list) or not 0<len(cells)<=MAX_CELLS:
        raise ValueError("support cell budget")
    out={}
    for c in cells:
        key=c["cell_id"]; area=c["area_m2"]
        if not text(key) or key in out or not number(area) or area<=0 or type(c["eligible"]) is not bool:
            raise ValueError("invalid common-support cell")
        out[key]=(area,c["eligible"])
    return out,sha(canonical(spec))


def values(field, support_ids, measurement, support_sha):
    unit,lo,hi,kind=SPECS[measurement]
    if (field.get("measurement")!=measurement or field.get("units")!=unit or
        field.get("quantity_support")!=kind or field.get("support_sha256")!=support_sha or
        not is_sha(field.get("source_sha256")) or not text(field.get("source_id")) or
        not text(field.get("forward_or_retrieval_method"))):
        raise ValueError("different physical quantity, units, support or missing provenance")
    native=field.get("native_resolution_m"); working=field.get("working_resolution_m")
    if not number(native) or not number(working) or native<=0 or working<native:
        raise ValueError("false spatial resolution")
    result={}
    for row in field["cells"]:
        key=row["cell_id"]; val=row.get("value"); valid=row.get("usable")
        if key not in support_ids or key in result or type(valid) is not bool:
            raise ValueError("invalid or duplicate field cell")
        if valid and (not number(val) or val<lo or (hi is not None and val>hi) or
                      (measurement=="LST_SKIN_K" and val<=0)):
            raise ValueError("invalid usable physical value")
        if not valid and val is not None:
            raise ValueError("unusable cell must be null; no zero imputation")
        result[key]=val if valid else None
    if set(result)!=set(support_ids):
        raise ValueError("all cells including missing must be explicit")
    return result


def compare(doc):
    if doc.get("schema")!="geo-obs-spatial-pair/0.1" or type(doc.get("is_synthetic")) is not bool:
        raise ValueError("explicit pair identity required")
    if doc.get("ledger_eligible") is not False or doc.get("operational") is not False:
        raise ValueError("shadow-only gate")
    m=doc.get("measurement")
    if m not in SPECS:
        raise ValueError("unsupported physical quantity; no SWE/FSC, NDSI/SWE or air/LST conversion")
    cells,sh=support(doc["support"])
    o=doc["observation"]; f=doc["forecast"]; policy=doc["policy"]
    ov=values(o,cells,m,sh); fv=values(f,cells,m,sh)
    if o["working_resolution_m"]!=f["working_resolution_m"]:
        raise ValueError("different working support")
    if doc["support"].get("working_resolution_m")!=o["working_resolution_m"]:
        raise ValueError("support resolution mismatch")
    minimum=policy.get("min_joint_eligible_coverage_pct")
    if not number(minimum) or not 0<minimum<=100 or not text(policy.get("policy_id")):
        raise ValueError("explicit predeclared coverage gate required")
    issued=utc(f["issued_utc"]); frozen=utc(f["frozen_utc"]); eval_time=utc(doc["evaluated_utc"])
    if not utc(policy["frozen_utc"])<=issued<=frozen<=eval_time:
        raise ValueError("policy/forecast chronology")
    start=o.get("effective_start_utc"); end=o.get("effective_end_utc"); available=o.get("available_utc")
    temporal=[]
    if start is None or end is None:
        temporal.append("UNKNOWN_EFFECTIVE_TIME")
    else:
        a,b=utc(start),utc(end)
        if a>b or frozen>a or eval_time<b:
            temporal.append("NON_PROSPECTIVE_OR_REVERSED_TIME")
        if utc(f["valid_start_utc"])!=a or utc(f["valid_end_utc"])!=b:
            temporal.append("TIME_SUPPORT_MISMATCH")
        if available is not None and not b<=utc(available)<=eval_time:
            temporal.append("AVAILABILITY_OUTSIDE_WINDOW")
    if available is None:
        temporal.append("UNKNOWN_AVAILABILITY")
    total=math.fsum(a for a,_ in cells.values())
    eligible=math.fsum(a for a,e in cells.values() if e)
    obs_area=math.fsum(a for k,(a,e) in cells.items() if e and ov[k] is not None)
    model_area=math.fsum(a for k,(a,e) in cells.items() if e and fv[k] is not None)
    pairs=[(a,ov[k],fv[k]) for k,(a,e) in cells.items() if e and ov[k] is not None and fv[k] is not None]
    joint=math.fsum(a for a,_,_ in pairs)
    coverage=100*joint/eligible if eligible else None
    reasons=list(temporal)
    if not eligible:
        reasons.append("NO_ELIGIBLE_AREA")
    elif not joint or coverage<minimum:
        reasons.append("LOW_OR_EMPTY_COMMON_COVERAGE")
    # Require explicit provenance classification, but never interpret it as independent truth.
    if o.get("quality_scope") not in ("DIAGNOSTIC_MASK_ONLY","AUDITED_MASK"):
        reasons.append("UNKNOWN_QA_SCOPE")
    if f.get("forward_model_status") not in ("EXPLICIT_UNVALIDATED","INDEPENDENTLY_VALIDATED"):
        reasons.append("NO_EXPLICIT_FORWARD_MODEL")
    result={"schema":"geo-obs-spatial-operator/0.1","measurement":m,"units":SPECS[m][0],
            "support_sha256":sh,"geometry_sha256":doc["support"]["geometry_sha256"],
            "is_synthetic":doc["is_synthetic"],"operational":False,"ledger_eligible":False,
            "assimilation":False,"weight_update":False,"physical_validation":False,
            "source_hashes_asserted":{"observation":o["source_sha256"],"forecast":f["source_sha256"]},
            "total_area_m2":total,"eligible_area_m2":eligible,"observation_usable_area_m2":obs_area,
            "forecast_usable_area_m2":model_area,"joint_usable_area_m2":joint,
            "joint_coverage_eligible_pct":coverage,"joint_coverage_total_pct":100*joint/total,
            "joint_cells":len(pairs),"independent_sample_count":None,
            "minimum_coverage_pct":minimum,"status":"BLOCKED" if reasons else "SHADOW_DIAGNOSTIC",
            "blockers":reasons,"metrics":None,
            "uncertainty_note":"No confidence interval from spatial cells; spatial dependence and observation/model uncertainty not estimated."}
    if not reasons:
        result["metrics"]={"observation_mean":math.fsum(a*x for a,x,y in pairs)/joint,
                           "forecast_mean":math.fsum(a*y for a,x,y in pairs)/joint,
                           "innovation_obs_minus_model":math.fsum(a*(x-y) for a,x,y in pairs)/joint,
                           "mae":math.fsum(a*abs(x-y) for a,x,y in pairs)/joint,
                           "rmse":math.sqrt(math.fsum(a*(x-y)**2 for a,x,y in pairs)/joint)}
    return result


def occurrence(subcells,threshold_kg_m2):
    """Explicit distributed snow state only; no inference from aggregate SWE.
    Returns a scenario occurrence proxy, not FSC, SWS, or an observation."""
    if not number(threshold_kg_m2) or threshold_kg_m2<=0 or not 0<len(subcells)<=MAX_CELLS:
        raise ValueError("explicit positive scenario threshold and distributed cells required")
    total=known=snow=0.
    for area,swe in subcells:
        if not number(area) or area<=0 or (swe is not None and (not number(swe) or swe<0)):
            raise ValueError("invalid distributed SWE")
        total+=area
        if swe is not None:
            known+=area
            if swe>=threshold_kg_m2:
                snow+=area
    return {"measurement":"POTENTIAL_SNOW_OCCURRENCE_NOT_FSC","threshold_kg_m2":threshold_kg_m2,
            "known_coverage_pct":100*known/total,"scenario_occurrence_pct":100*snow/known if known else None,
            "ledger_eligible":False}


def fixture():
    support_doc={"schema":"geo-obs-common-support/0.1","geometry_sha256":"a"*64,"grid_id":"synthetic-grid",
                 "crs":"EPSG:32631","working_resolution_m":20,
                 "cells":[{"cell_id":"a","area_m2":100,"eligible":True},{"cell_id":"b","area_m2":300,"eligible":True},
                          {"cell_id":"c","area_m2":100,"eligible":False}]}
    sh=sha(canonical(support_doc))
    common={"measurement":"FSC_ON_GROUND_PCT","units":"%","quantity_support":"ground_fraction",
            "support_sha256":sh,"native_resolution_m":20,"working_resolution_m":20,
            "source_sha256":"b"*64,"source_id":"synthetic","forward_or_retrieval_method":"fixture"}
    def rows(a,b,c):
        return [{"cell_id":k,"value":v,"usable":v is not None} for k,v in zip("abc",(a,b,c))]
    t="2026-12-15T10:00:00Z"
    obs=dict(common,cells=rows(0,100,None),effective_start_utc=t,effective_end_utc=t,
             available_utc="2026-12-15T12:00:00Z",quality_scope="DIAGNOSTIC_MASK_ONLY")
    fc=dict(common,cells=rows(20,80,None),issued_utc="2026-12-14T06:00:00Z",frozen_utc="2026-12-14T07:00:00Z",
            valid_start_utc=t,valid_end_utc=t,forward_model_status="EXPLICIT_UNVALIDATED")
    return {"schema":"geo-obs-spatial-pair/0.1","is_synthetic":True,"ledger_eligible":False,"operational":False,
            "measurement":"FSC_ON_GROUND_PCT","support":support_doc,"observation":obs,"forecast":fc,
            "policy":{"policy_id":"synthetic-only","frozen_utc":"2026-12-14T00:00:00Z","min_joint_eligible_coverage_pct":60},
            "evaluated_utc":"2026-12-16T00:00:00Z"}


def self_test():
    import copy
    f=fixture(); r=compare(f)
    assert r["status"]=="SHADOW_DIAGNOSTIC" and r["metrics"]["observation_mean"]==75
    assert r["metrics"]["forecast_mean"]==65 and r["metrics"]["innovation_obs_minus_model"]==10
    assert r["joint_coverage_total_pct"]==80 and r["joint_coverage_eligible_pct"]==100
    x=copy.deepcopy(f);x["observation"]["cells"][1].update(value=None,usable=False)
    assert compare(x)["metrics"] is None
    x=copy.deepcopy(f);x["observation"]["available_utc"]=None
    assert "UNKNOWN_AVAILABILITY" in compare(x)["blockers"]
    x=copy.deepcopy(f);x["forecast"]["frozen_utc"]="2026-12-15T11:00:00Z"
    assert compare(x)["metrics"] is None
    x=copy.deepcopy(f);x["forecast"]["valid_end_utc"]="2026-12-15T11:00:00Z"
    assert "TIME_SUPPORT_MISMATCH" in compare(x)["blockers"]
    for key,value in (("measurement","SWE"),("units","kg/m2"),("support_sha256","c"*64),("native_resolution_m",60)):
        x=copy.deepcopy(f);x["forecast"][key]=value
        try:
            compare(x)
        except ValueError:
            pass
        else:
            raise AssertionError("incompatible forecast accepted")
    assert occurrence([(1,10),(1,10)],5)["scenario_occurrence_pct"]==100
    assert occurrence([(1,0),(1,20)],5)["scenario_occurrence_pct"]==50
    assert occurrence([(1,None)],5)["scenario_occurrence_pct"] is None
    print("SOO common support, chronology, coverage, semantic rejection and distributed state PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--pair",type=Path)
    p.add_argument("--pair-sha256")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not all((a.pair,a.pair_sha256,a.out)):
        p.error("pinned private pair and new output required")
    if a.pair.stat().st_size>32*1024*1024:
        raise ValueError("pair byte cap")
    raw=a.pair.read_bytes()
    if not is_sha(a.pair_sha256) or sha(raw)!=a.pair_sha256:
        raise ValueError("pair digest mismatch")
    report=compare(json.loads(raw))
    report["input_sha256"]=a.pair_sha256
    report["sha256_receipt"]=sha(canonical(report))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    return 0 if report["status"]=="SHADOW_DIAGNOSTIC" else 2


if __name__=="__main__":
    raise SystemExit(main())
