#!/usr/bin/env python3
"""Archived single-run cloud predictors. Retrospective, no skill or live claim."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import urllib.parse
import urllib.request
from urllib.error import HTTPError

MODELS=("ecmwf_ifs025","icon_eu","meteofrance_arome_france_hd")
ROUTE={"masella":"T31TDG","la-molina":"T31TDG","grandvalira":"T31TCH"}
DATES=("2026-12-05","2026-12-07","2026-12-10","2026-12-12","2026-12-15")
FIELDS=("cloud_cover","cloud_cover_low","cloud_cover_mid","cloud_cover_high")
ENDPOINT="https://single-runs-api.open-meteo.com/v1/forecast"
UTC=timezone.utc
MAX_BYTES=262144
MAX_CALLS=15

def sha(b): return hashlib.sha256(b).hexdigest()
def iso(t): return t.astimezone(UTC).isoformat().replace("+00:00","Z")
def utc(label):
    t=datetime.fromisoformat(label)
    if t.tzinfo is None: t=t.replace(tzinfo=UTC)
    if t.utcoffset()!=timedelta(0): raise ValueError("non-UTC time")
    return t
def finite(x): return type(x) in (float,int) and math.isfinite(x)

def schedule(dev,hold):
    rows={}
    for cohort,doc in (("development",dev),("holdout",hold)):
        for s in doc["samples"]:
            m=re.fullmatch(r"CLMS_WSI_FSC_020m_(T31T[A-Z]{2})_(\d{8}T\d{6})_S2[A-D]_V200",s["name"])
            if not m or m.group(1)!=s["tile"]: raise ValueError("invalid FSC identity")
            target=datetime.strptime(m.group(2),"%Y%m%dT%H%M%S").replace(tzinfo=UTC)
            if target.date().isoformat()!=s["date"] or target.date().isoformat() not in DATES: raise ValueError("invalid target date")
            run=(target-timedelta(days=1)).replace(hour=12,minute=0,second=0,microsecond=0)
            for site,tile in ROUTE.items():
                if tile!=s["tile"]: continue
                key=(site,s["date"])
                if key in rows: raise ValueError("duplicate target")
                rows[key]={"site":site,"date":s["date"],"cohort":cohort,"fsc_id":s["id"],"target":target,"run":run}
    if set(rows)!={(s,d) for s in ROUTE for d in DATES}: raise ValueError("incomplete schedule")
    return [rows[k] for k in sorted(rows)]

def query(model,lat,lon,run):
    if model not in MODELS: raise ValueError("model not fixed")
    return ENDPOINT+"?"+urllib.parse.urlencode({"latitude":lat,"longitude":lon,"models":model,
        "run":run.strftime("%Y-%m-%dT%H:%M"),"hourly":",".join(FIELDS),
        "timezone":"UTC","elevation":"nan","cell_selection":"nearest","forecast_days":2})

def parse(raw,run,target,lat,lon):
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get("error") or d.get("utc_offset_seconds")!=0: raise ValueError("bad UTC response")
    a,b=d.get("latitude"),d.get("longitude")
    if not all(finite(x) for x in (a,b)) or not (-90<=a<=90 and -180<=b<=180): raise ValueError("bad reported location")
    distance=111.2*math.hypot(a-lat,(b-lon)*math.cos(math.radians(lat)))
    if distance>30: raise ValueError("reported cell too distant")
    h=d["hourly"];units=d["hourly_units"];times=[utc(s) for s in h["time"]]
    if not times or times!=sorted(set(times)) or any(t.minute or t.second or t.microsecond for t in times): raise ValueError("bad time axis")
    before=target.replace(minute=0,second=0,microsecond=0);after=before+timedelta(hours=1)
    if not run<before<=target<after or before not in times or after not in times: raise ValueError("missing bracketing valid hours")
    i,j=times.index(before),times.index(after)
    if j!=i+1: raise ValueError("noncontiguous bracket")
    alpha=(target-before).total_seconds()/3600
    values={}
    for k in FIELDS:
        series=h.get(k)
        if units.get(k)!="%" or not isinstance(series,list) or len(series)!=len(times):
            values[k]={"status":"UNKNOWN_SCHEMA","interpolated_pct":None};continue
        x,y=series[i],series[j]
        if not all(finite(v) and 0<=v<=100 for v in (x,y)):
            values[k]={"status":"UNKNOWN_VALUE","interpolated_pct":None};continue
        values[k]={"status":"VALID","before_pct":x,"after_pct":y,"interpolated_pct":x+(y-x)*alpha}
    return {"returned_lat":a,"returned_lon":b,"distance_km":distance,"valid_before_utc":iso(before),
            "valid_after_utc":iso(after),"lead_hours":(target-run).total_seconds()/3600,
            "fields":values,"status":"READ" if values["cloud_cover"]["status"]=="VALID" else "PARTIAL"}

def acquire(model,dev,hold,out):
    from geo_obs_geo05_synthetic import load_boundary
    from pyproj import Transformer
    transform=Transformer.from_crs(32631,4326,always_xy=True)
    loc={}
    for site in ROUTE:
        geom,_=load_boundary(site);p=geom.representative_point()
        lon,lat=transform.transform(p.x,p.y);loc[site]=(round(lat,6),round(lon,6))
    rows=[]
    for q in schedule(dev,hold):
        site,date=q["site"],q["date"];lat,lon=loc[site];run,target=q["run"],q["target"]
        row={k:v for k,v in q.items() if k not in ("run","target")}
        row.update(model=model,requested_lat=lat,requested_lon=lon,requested_run_utc=iso(run),target_utc=iso(target),
                   historical_availability_utc=None,run_provenance="EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED",
                   status="UNKNOWN",request_utc=iso(datetime.now(UTC)))
        url=query(model,lat,lon,run);row["request_url"]=url
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO-OBS-research/0.1"}),timeout=15) as response:
                raw=response.read(MAX_BYTES+1)
            if not raw or len(raw)>MAX_BYTES: raise ValueError("response cap")
            name=site+"-"+date+".json";(out/name).write_bytes(raw)
            row.update(raw_filename=name,raw_sha256=sha(raw),raw_bytes=len(raw),acquired_utc=iso(datetime.now(UTC)))
            row.update(parse(raw,run,target,lat,lon))
        except HTTPError as exc:
            row.update(error_type="HTTPError",http_status=exc.code)
        except Exception as exc:
            row["error_type"]=type(exc).__name__
        rows.append(row)
    if len(rows)!=MAX_CALLS: raise ValueError("unexpected call count")
    return {"schema":"geo-obs-atmosphere-archive/0.1","model":model,"rows":rows,"expected":MAX_CALLS,
            "read":sum(r["status"]=="READ" for r in rows),
            "validation_class":"RETROSPECTIVE_ATMOSPHERIC_DEVELOPMENT",
            "ledger_eligible":False,"source":"Open-Meteo Single Runs API, ECMWF/DWD/Météo-France, CC BY 4.0; provider-processed forecast, not original native GRIB",
            "scope":"Prior-day 12Z requested cycle only. Historical dissemination timestamp not proven; not prospective. One representative cell per resort; cloud cover is not clear-sky probability or optical valid area. No observed CLD predictor, no forecast fallback."}

def self_test():
    r=datetime(2026,12,4,12,tzinfo=UTC);t=datetime(2026,12,5,10,50,tzinfo=UTC)
    d={"utc_offset_seconds":0,"latitude":42.3,"longitude":1.9,"hourly_units":{k:"%" for k in FIELDS},
       "hourly":{"time":["2026-12-05T10:00","2026-12-05T11:00"],**{k:[0,60] for k in FIELDS}}}
    assert math.isclose(parse(json.dumps(d).encode(),r,t,42.3,1.9)["fields"]["cloud_cover"]["interpolated_pct"],50)
    d["hourly"]["cloud_cover"]=[0,None]
    assert parse(json.dumps(d).encode(),r,t,42.3,1.9)["status"]=="PARTIAL"
    try: parse(json.dumps(d).encode(),t,t,42.3,1.9)
    except ValueError: pass
    else: raise AssertionError("future initialization accepted")
    assert "run=2026-12-04T12%3A00" in query(MODELS[0],42.3,1.9,r)
    print("Atmospheric time, units and missing-data tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--model",choices=MODELS)
    for k in ("dev","holdout","out"):p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not all((a.model,a.dev,a.holdout,a.out)):p.error("fixed manifests, model and out required")
    dev=a.dev.read_bytes();hold=a.holdout.read_bytes()
    if hashlib.sha1(b"blob "+str(len(hold)).encode()+b"\x00"+hold).hexdigest()!="4279913a0873bc1bf3a6df4ee46b1752b855d32a":
        raise ValueError("holdout manifest changed")
    a.out.mkdir(parents=True,exist_ok=False)
    report=acquire(a.model,json.loads(dev),json.loads(hold),a.out)
    report.update(development_manifest_sha256=sha(dev),holdout_manifest_sha256=sha(hold))
    report["sha256_receipt"]=sha(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (a.out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("archive read",report["read"],"/",report["expected"])
    return 0 if report["read"] else 2
if __name__=="__main__": raise SystemExit(main())
