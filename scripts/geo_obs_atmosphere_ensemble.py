#!/usr/bin/env python3
"""Equal-weight cloud proxies; model spread is not a probability interval."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median

MODELS=("ecmwf_ifs025","icon_eu","meteofrance_arome_france_hd")
GROUPS={"total":("cloud_cover",MODELS[:2]),"high":("cloud_cover_high",MODELS)}
AUDIT_SHA256="d639d173603d7313f12bb05ab868684288a1da0cd8150737c5d8984a9365b4db"
DEV={"2026-12-07","2026-12-15"}
DATES=DEV|{"2026-12-05","2026-12-10","2026-12-12"}
SITES={"masella","la-molina","grandvalira"}

def proxy(fields,group):
    """No outcome input; only fixed complete support and original model values."""
    field,members=GROUPS[group]
    values={}
    missing=[]
    for model in members:
        x=fields.get(model,{}).get(field)
        if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=100:
            missing.append(model)
        else:
            values[model]=100-x
    result={"field":field,"expected_members":list(members),"members":values,"missing_members":missing,
            "status":"UNKNOWN" if missing else "COMPLETE",
            "mean_proxy_pct":None,"median_proxy_pct":None,"min_proxy_pct":None,"max_proxy_pct":None,"spread_pp":None}
    if not missing:
        v=list(values.values())
        result.update(mean_proxy_pct=mean(v),median_proxy_pct=median(v),min_proxy_pct=min(v),
                      max_proxy_pct=max(v),spread_pp=max(v)-min(v))
    return result

def errors(pairs):
    if not pairs:return None
    e=[p-y for p,y in pairs]
    return {"n":len(e),"mae_pp":mean(map(abs,e)),"rmse_pp":math.sqrt(mean(x*x for x in e)),"bias_pp":mean(e)}

def evaluate(doc):
    rows=[];keys=set()
    for r in doc["rows"]:
        key=(r["site"],r["date"])
        if key in keys:raise ValueError("duplicate observation")
        keys.add(key)
        y=r["o3_available"]
        if type(y) not in (int,float) or not math.isfinite(y) or not 0<=y<=1:raise ValueError("invalid observed availability")
        fields={m:r["models"][m]["fields_pct"] for m in MODELS}
        rows.append({"site":key[0],"date":key[1],"observed_pct":100*y,"groups":{g:proxy(fields,g) for g in GROUPS}})
    if keys!={(s,d) for s in SITES for d in DATES}:raise ValueError("unexpected cases")
    def aggregate(group,subset):
        valid=[r for r in subset if r["groups"][group]["status"]=="COMPLETE"]
        result={"expected":len(subset),"n":len(valid),"metrics":{},"common_cases":[[r["site"],r["date"]] for r in valid]}
        for k in ("mean_proxy_pct","median_proxy_pct"):
            result["metrics"][k]=errors([(r["groups"][group][k],r["observed_pct"]) for r in valid])
        for model in GROUPS[group][1]:
            result["metrics"][model]=errors([(r["groups"][group]["members"][model],r["observed_pct"]) for r in valid])
        result["metrics"]["always_available"]=errors([(100,r["observed_pct"]) for r in valid])
        result["spread_mean_pp"]=mean(r["groups"][group]["spread_pp"] for r in valid) if valid else None
        result["within_member_range_count"]=sum(r["groups"][group]["min_proxy_pct"]<=r["observed_pct"]<=r["groups"][group]["max_proxy_pct"] for r in valid)
        return result
    groups={}
    for g in GROUPS:
        bydate={d:aggregate(g,[r for r in rows if r["date"]==d]) for d in sorted(DATES)}
        groups[g]={"all":aggregate(g,rows),"previous_geometry_holdout":aggregate(g,[r for r in rows if r["date"] not in DEV]),"by_date":bydate}
        vals=[x["metrics"]["mean_proxy_pct"]["mae_pp"] for x in bydate.values() if x["n"]]
        groups[g]["equal_available_date_mean_mae_pp"]=mean(vals) if vals else None
    return {"schema":"geo-obs-atmosphere-ensemble/0.1","source_audit_sha256":AUDIT_SHA256,
            "validation_class":"RETROSPECTIVE_DEVELOPMENT_ONLY","ledger_eligible":False,
            "note":"Uncalibrated equal weights. No cross-field substitution, no incomplete-member average. Min/max is model range, not a confidence interval. All dates examined.",
            "groups":groups,"rows":rows}

def self_test():
    a={m:{"cloud_cover":0,"cloud_cover_high":0} for m in MODELS}
    a[MODELS[0]]["cloud_cover"]=60
    assert proxy(a,"total")["mean_proxy_pct"]==70
    assert proxy(a,"total")["spread_pp"]==60
    a[MODELS[1]]["cloud_cover"]=None
    assert proxy(a,"total")["mean_proxy_pct"] is None
    assert proxy(a,"high")["mean_proxy_pct"]==100
    a[MODELS[2]]["cloud_cover_high"]=float("nan")
    assert proxy(a,"high")["status"]=="UNKNOWN"
    assert errors([]) is None
    print("Fixed ensemble support, missing data and metric tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--audit",type=Path);p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.audit or not a.out:p.error("pinned audit JSON and out required")
    raw=a.audit.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=AUDIT_SHA256:raise ValueError("audit identity")
    result=evaluate(json.loads(raw))
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False);f.write("\n")
    return 0
if __name__=="__main__":raise SystemExit(main())
