#!/usr/bin/env python3
"""Compare archived cloud predictors with frozen FSC availability; no calibration."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

from geo_obs_atmosphere import MODELS, DATES, ROUTE, parse, utc
from geo_obs_observability_pareto import load_archive

EXPECTED={(s,d) for s in ROUTE for d in DATES}
DEV={"2026-12-07","2026-12-15"}
HOLD=set(DATES)-DEV
OBS_PINS={
    "development": {
        "masella":"a730c12b33f1ad33099377d0e9734f31a50519a6a70deec425e38c1640635516",
        "la-molina":"2984b009e7fa40896c1b6c3ded65f69f978a29bf997517b6220a48d005e7e596",
        "grandvalira":"31082d397565c4f6998975af0afdfcb9635462e3015eb9109b2cdf7adcb277f5"},
    "holdout":{
        "masella":"2d6ce6906750d4625ec21087baa514209046373300ffc86240278e6a5a631e14",
        "la-molina":"9cbb1414f0c8b126c9e7aa33e6b2a8576f8cafbd3efedfa8c4ceb97232eafb43",
        "grandvalira":"d2b221733593d993a1a3e37de381a8e4b077e3cbb97ad5a33e86c570ccabeb70"}}

def sha(raw): return hashlib.sha256(raw).hexdigest()

def observations(folder):
    out={}
    for cohort,pins in OBS_PINS.items():
        for site,digest in pins.items():
            filename="geo-obs-observability-"+("holdout-" if cohort=="holdout" else "")+site+".zip"
            p=folder/filename
            rows=load_archive(p,digest,cohort)
            with zipfile.ZipFile(p) as z:
                for r in rows:
                    if r["status"]!="PASS" or r["site"]!=site:
                        raise ValueError("unapproved observation")
                    key=(site,r["date"])
                    raw=json.loads(z.read(r["date"]+".json"))
                    g=r["radii"]["10000"]["gates"]["illuminated_open"]
                    base=r["radii"]["10000"]["gates"]["all_domain"]
                    if key in out or g["area_m2"]<=0 or base["area_m2"]<=0:
                        raise ValueError("duplicate or empty observation")
                    out[key]={"fsc_id":raw["sample"]["id"],"target":raw["extra_diagnostic"]["nominal_sensing_utc"],
                              "source_sha256":r["source_sha256"],"cohort":cohort,
                              "availability_o3":g["qa03_area_m2"]/g["area_m2"],
                              "availability_domain":base["qa03_area_m2"]/base["area_m2"],
                              "area_m2":g["area_m2"]}
    if set(out)!=EXPECTED: raise ValueError("incomplete observations")
    return out

def forecast_receipts(path,digest,obs):
    raw=path.read_bytes()
    if sha(raw)!=digest or len(raw)>15_000_000: raise ValueError("forecast ZIP identity")
    out={}
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>60 or any(i.file_size>1_000_000 for i in z.infolist()) or z.testzip() is not None:
            raise ValueError("unexpected ZIP or CRC")
        for model in MODELS:
            prefix=model+"/"
            if prefix+"receipt.json" not in names: continue
            r=json.loads(z.read(prefix+"receipt.json"));h=r.pop("sha256_receipt")
            if sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())!=h:
                raise ValueError("forecast receipt hash")
            if r["model"]!=model or r["ledger_eligible"] is not False or r["expected"]!=15:
                raise ValueError("unexpected receipt")
            keys=set()
            for row in r["rows"]:
                key=(row["site"],row["date"]);o=obs[key]
                if key in keys or row["model"]!=model or row["fsc_id"]!=o["fsc_id"] or row["cohort"]!=o["cohort"]:
                    raise ValueError("forecast target mismatch")
                keys.add(key)
                t=utc(row["target_utc"]);run=utc(row["requested_run_utc"])
                from datetime import timedelta
                if t!=utc(o["target"]) or run!=(t-timedelta(days=1)).replace(hour=12,minute=0,second=0,microsecond=0):
                    raise ValueError("forecast cycle mismatch")
                val=None
                if row["status"]=="READ":
                    filename=row["raw_filename"]
                    if filename!=row["site"]+"-"+row["date"]+".json":
                        raise ValueError("unexpected raw filename")
                    b=z.read(prefix+filename)
                    if len(b)!=row["raw_bytes"] or sha(b)!=row["raw_sha256"]:
                        raise ValueError("raw forecast hash mismatch")
                    p=parse(b,run,t,row["requested_lat"],row["requested_lon"])
                    if p["status"]!="READ" or p["fields"]!=row["fields"]:
                        raise ValueError("forecast decode mismatch")
                    val=1-p["fields"]["cloud_cover"]["interpolated_pct"]/100
                out[(model,*key)]={"clear_fraction_proxy":val,"status":row["status"],"error_type":row.get("error_type"),"http_status":row.get("http_status")}
            if keys!=EXPECTED: raise ValueError("incomplete model receipt")
    return out

def metrics(pairs):
    if not pairs:return None
    return {"n":len(pairs),"mae":sum(abs(p-y) for p,y in pairs)/len(pairs),
            "bias":sum(p-y for p,y in pairs)/len(pairs),
            "rmse":math.sqrt(sum((p-y)**2 for p,y in pairs)/len(pairs))}

def report(obs,fc):
    result={"schema":"geo-obs-atmosphere-development-evaluation/0.1",
            "ledger_eligible":False,"validation_class":"RETROSPECTIVE_DEVELOPMENT_ONLY",
            "note":"Cloud complement is an uncalibrated proxy, not a probability. All 5 dates already inspected; no independent skill claim.",
            "models":{},"common_support":{},"rows":[]}
    # Development dates only for the availability climatology; no fitting to reserved dates.
    baseline=sum(o["availability_o3"] for k,o in obs.items() if k[1] in DEV)/sum(k[1] in DEV for k in obs)
    result["development_mean_availability"]=baseline
    for site,date in sorted(obs):
        o=obs[site,date];result["rows"].append({"site":site,"date":date,**o,
            "models":{m:fc.get((m,site,date),{"clear_fraction_proxy":None,"status":"ABSENT"}) for m in MODELS}})
    def compare(model,keys):
        pairs=[(fc[(model,*k)]["clear_fraction_proxy"],obs[k]["availability_o3"]) for k in keys
               if fc.get((model,*k),{}).get("clear_fraction_proxy") is not None]
        return {"available":len(pairs),"expected":len(keys),"proxy":metrics(pairs),
                "always_available":metrics([(1.,y) for _,y in pairs]),
                "development_mean":metrics([(baseline,y) for _,y in pairs])}
    for model in MODELS:
        result["models"][model]={cohort:compare(model,[k for k in sorted(obs) if k[1] in dates])
                                 for cohort,dates in (("development",DEV),("previous_holdout_now_development",HOLD))}
    common=[k for k in sorted(obs) if all(fc.get((m,*k),{}).get("clear_fraction_proxy") is not None for m in MODELS)]
    result["common_support"]["site_dates"]=[list(k) for k in common]
    result["common_support"]["models"]={m:compare(m,common) for m in MODELS}
    return result

def self_test():
    assert metrics([(0,1),(1,1)])=={"n":2,"mae":.5,"bias":-.5,"rmse":math.sqrt(.5)}
    assert metrics([]) is None
    print("Atmospheric paired support metric tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true");p.add_argument("--observations",type=Path)
    p.add_argument("--forecasts",type=Path);p.add_argument("--sha256");p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not all((a.observations,a.forecasts,a.sha256,a.out)):p.error("pinned observations, forecast ZIP, SHA256 and output required")
    obs=observations(a.observations);fc=forecast_receipts(a.forecasts,a.sha256,obs)
    r=report(obs,fc);r["forecast_zip_sha256"]=a.sha256
    with a.out.open("x",encoding="utf-8") as o:json.dump(r,o,indent=2,allow_nan=False);o.write("\n")
    print("paired common support",len(r["common_support"]["site_dates"]),"/15")
    return 0
if __name__=="__main__": raise SystemExit(main())
