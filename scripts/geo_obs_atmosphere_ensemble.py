#!/usr/bin/env python3
"""Equal-weight cloud proxies; model spread is not a probability interval."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
import zipfile

MODELS=("ecmwf_ifs025","icon_eu","meteofrance_arome_france_hd")
GROUPS={"total":("cloud_cover",MODELS[:2]),"high":("cloud_cover_high",MODELS)}
AUDIT_SHA256="d639d173603d7313f12bb05ab868684288a1da0cd8150737c5d8984a9365b4db"
DEV={"2026-12-07","2026-12-15"}
DATES=DEV|{"2026-12-05","2026-12-10","2026-12-12"}
SITES={"masella","la-molina","grandvalira"}


ORIGINAL_ZIP="bd248ede5552b414da339331a8b19c2d21461bedbaa3166ef0facebbb18891bd"
RETRY_ZIP="586f8c9b3a384b6055654896ab6db58913ea643edb3bfd967e3a58e83e01d7b7"

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def verified_zip(path,expected):
    raw=path.read_bytes()
    if len(raw)>1_000_000 or digest(raw)!=expected:
        raise ValueError("archive identity")
    z=zipfile.ZipFile(path)
    names=z.namelist()
    if len(names)!=len(set(names)) or len(names)>60 or any(i.file_size>262144 for i in z.infolist()) or z.testzip() is not None:
        z.close()
        raise ValueError("archive structure")
    return z

def checked_receipt(z,name):
    r=json.loads(z.read(name));h=r.pop("sha256_receipt")
    if digest(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())!=h:
        raise ValueError("receipt checksum")
    return r,h

def overlay_retry(doc,original,retry):
    """Append only original transport failures; exact requests and raw values verified."""
    from geo_obs_atmosphere import parse, utc, FIELDS
    bykey={(r["site"],r["date"]):r for r in doc["rows"]}
    missing={(r["model"],r["site"],r["date"]) for r in doc["missing_transport"]}
    if len(missing)!=3:
        raise ValueError("unexpected original missing set")
    with verified_zip(original,ORIGINAL_ZIP) as a,verified_zip(retry,RETRY_ZIP) as z:
        r,rh=checked_receipt(z,"receipt.json")
        if r["source_archive_sha256"]!=ORIGINAL_ZIP or r["source_run"]!=50518935431 or r["ledger_eligible"] is not False or r["expected"]!=3:
            raise ValueError("retry provenance")
        seen=set();files={"receipt.json"}
        for row in r["rows"]:
            model,site,day=(row[k] for k in ("model","site","date"))
            key=(model,site,day)
            if key not in missing or key in seen:
                raise ValueError("retry not an original missing case")
            seen.add(key)
            old,pin=checked_receipt(a,model+"/receipt.json")
            if pin!=row["original_receipt_sha256"]:
                raise ValueError("original receipt pin")
            orig=[v for v in old["rows"] if (v["site"],v["date"])==(site,day)]
            if len(orig)!=1 or orig[0].get("error_type")!="URLError" or "raw_filename" in orig[0]:
                raise ValueError("original response was not a transport failure")
            for k in ("model","site","date","request_url","requested_lat","requested_lon","requested_run_utc","target_utc","fsc_id","cohort"):
                if orig[0][k]!=row[k]:
                    raise ValueError("retry changed request")
            slot=bykey[(site,day)]["models"][model]
            if slot.get("error_type")!="URLError" or any(v is not None for v in slot["fields_pct"].values()):
                raise ValueError("attempted overwrite")
            name=row["raw_filename"]
            if name!=f"{model}-{site}-{day}.json":
                raise ValueError("retry filename")
            files.add(name);raw=z.read(name)
            if len(raw)!=row["raw_bytes"] or digest(raw)!=row["raw_sha256"]:
                raise ValueError("raw retry hash")
            p=parse(raw,utc(row["requested_run_utc"]),utc(row["target_utc"]),row["requested_lat"],row["requested_lon"])
            if p["fields"]!=row["fields"] or p["status"]!=row["status"]:
                raise ValueError("retry decode changed")
            slot.update(fields_pct={f:p["fields"][f]["interpolated_pct"] for f in FIELDS},
                        status=p["status"],raw_sha256=row["raw_sha256"],distance_km=p["distance_km"],
                        error_type=None,retry_receipt_sha256=rh,original_error_type="URLError")
        if seen!=missing or set(z.namelist())!=files:
            raise ValueError("retry support incomplete")
    return doc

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
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--audit",type=Path);p.add_argument("--out",type=Path);p.add_argument("--original-archive",type=Path);p.add_argument("--retry-archive",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.audit or not a.out:p.error("pinned audit JSON and out required")
    raw=a.audit.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=AUDIT_SHA256:raise ValueError("audit identity")
    doc=json.loads(raw)
    if bool(a.original_archive)!=bool(a.retry_archive):p.error("both archives required for retry overlay")
    if a.retry_archive:doc=overlay_retry(doc,a.original_archive,a.retry_archive)
    result=evaluate(doc)
    result["original_archive_sha256"]=ORIGINAL_ZIP
    result["retry_archive_sha256"]=RETRY_ZIP if a.retry_archive else None
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False);f.write("\n")
    return 0
if __name__=="__main__":raise SystemExit(main())
