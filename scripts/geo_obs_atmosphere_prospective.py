#!/usr/bin/env python3
"""Prospective archive of original cloud forecasts; fail closed at cutoff."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import urllib.request
from urllib.error import HTTPError

from geo_obs_atmosphere import MODELS, FIELDS, MAX_BYTES, query, parse, utc, iso, sha

MANIFEST_BLOB="90daad546fc5f073d2e50500dc8a77aa05ff68ff"
ENSEMBLE_BLOB="3dfcbe91529a032208c2a00e653660f9e1f02b01"
GATE_BLOB="ec80fcb131f242f92879eb92104fffc0a63d373c"
UTC=timezone.utc

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()

def validate(raw):
    if blob(raw)!=MANIFEST_BLOB:
        raise ValueError("prospective manifest changed")
    for name,pin in (("geo_obs_atmosphere_ensemble.py",ENSEMBLE_BLOB),("geo_obs_observability.py",GATE_BLOB)):
        if blob(Path(__file__).with_name(name).read_bytes())!=pin:
            raise ValueError("frozen algorithm changed")
    doc=json.loads(raw)
    if tuple(doc["models"])!=MODELS or tuple(doc["fields"])!=FIELDS:
        raise ValueError("model or field contract changed")
    return doc

def timing(day,doc,now):
    cutoff=utc(day+"T00:00:00Z")
    run=cutoff-timedelta(hours=12)
    if not utc(doc["first_target_utc_day"]+"T00:00:00Z")<=cutoff<utc(doc["planned_end_exclusive_utc_day"]+"T00:00:00Z"):
        raise ValueError("outside preregistered period")
    if not run<=now<cutoff:
        raise ValueError("capture must complete before target UTC day")
    return run,cutoff

def extract_window(raw,run,cutoff,lat,lon):
    # Four bracketing interval checks share the previously audited parser.
    intervals=[parse(raw,run,cutoff+timedelta(hours=h,minutes=30),lat,lon) for h in range(9,13)]
    d=json.loads(raw);h=d["hourly"];times=[utc(t) for t in h["time"]]
    desired=[cutoff+timedelta(hours=x) for x in range(9,14)]
    indices=[times.index(t) for t in desired]
    fields={}
    for k in FIELDS:
        ok=all(p["fields"][k]["status"]=="VALID" for p in intervals)
        fields[k]={"status":"VALID" if ok else "UNKNOWN","hourly_pct":[h[k][i] for i in indices] if ok else None}
    return {"returned_lat":intervals[0]["returned_lat"],"returned_lon":intervals[0]["returned_lon"],
            "distance_km":intervals[0]["distance_km"],"valid_utc":[iso(t) for t in desired],"fields":fields}

def run_capture(doc,day,out):
    run,cutoff=timing(day,doc,datetime.now(UTC))
    rows=[]
    for model in MODELS:
        for site,loc in sorted(doc["sites"].items()):
            before=datetime.now(UTC)
            lat,lon=loc["lat"],loc["lon"]
            url=query(model,lat,lon,run)
            row={"model":model,"site":site,"requested_lat":lat,"requested_lon":lon,
                 "requested_run_utc":iso(run),"request_utc":iso(before),"request_url":url,
                 "status":"UNKNOWN","historical_availability_utc":None,
                 "run_provenance":"EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED"}
            if before>=cutoff:
                row["status"]="CUTOFF_MISSED";rows.append(row);continue
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO-OBS-prospective/0.1"}),timeout=15) as response:
                    raw=response.read(MAX_BYTES+1)
                acquired=datetime.now(UTC)
                if not raw or len(raw)>MAX_BYTES:
                    raise ValueError("response cap")
                name=f"{model}-{site}.json";(out/name).write_bytes(raw)
                row.update(raw_filename=name,raw_sha256=sha(raw),raw_bytes=len(raw),acquired_utc=iso(acquired))
                if not before<=acquired<cutoff:
                    row["status"]="CUTOFF_MISSED"
                else:
                    row.update(extract_window(raw,run,cutoff,lat,lon),status="CAPTURED")
            except HTTPError as exc:
                row.update(error_type="HTTPError",http_status=exc.code)
            except Exception as exc:
                row["error_type"]=type(exc).__name__
            rows.append(row)
    finished=datetime.now(UTC)
    summary={"schema":"geo-obs-atmosphere-prospective-capture/0.1","protocol_git_blob":MANIFEST_BLOB,
             "ensemble_git_blob":ENSEMBLE_BLOB,"gate_git_blob":GATE_BLOB,"target_utc_day":day,
             "cutoff_utc":iso(cutoff),"capture_finished_utc":iso(finished),
             "expected":9,"captured":sum(r["status"]=="CAPTURED" for r in rows),
             "rows":rows,"ledger_eligible":False,
             "status":"PENDING_EXTERNAL_ARTIFACT_TIMESTAMP_VERIFICATION" if finished<cutoff else "CUTOFF_MISSED",
             "note":"Future hourly forecast archive only; no FSC outcomes retrieved. Independently verify artifact creation before cutoff and sensing time. Missing values remain unknown; no later recapture."}
    summary["sha256_receipt"]=sha(json.dumps(summary,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (out/"receipt.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    print("prospective capture",summary["captured"],"/9",summary["status"])
    return 0 if summary["captured"]==9 and finished<cutoff else 2

def self_test():
    doc={"first_target_utc_day":"2026-12-20","planned_end_exclusive_utc_day":"2027-01-11"}
    r,c=timing("2026-12-20",doc,utc("2026-12-19T18:00:00Z"))
    assert iso(r)=="2026-12-19T12:00:00Z"
    try:timing("2026-12-20",doc,c)
    except ValueError:pass
    else:raise AssertionError("late capture accepted")
    d={"utc_offset_seconds":0,"latitude":42.3,"longitude":1.9,"hourly_units":{k:"%" for k in FIELDS},
       "hourly":{"time":[f"2026-12-20T{h:02d}:00" for h in range(9,14)],**{k:[0,10,20,30,40] for k in FIELDS}}}
    d["hourly"]["cloud_cover"]=[None]*5
    x=extract_window(json.dumps(d).encode(),r,c,42.3,1.9)
    assert x["fields"]["cloud_cover"]["status"]=="UNKNOWN" and x["fields"]["cloud_cover_high"]["hourly_pct"]==[0,10,20,30,40]
    print("Prospective cutoff and hourly missing-field tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--manifest",type=Path);p.add_argument("--day");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test()
        if a.manifest:validate(a.manifest.read_bytes())
        return 0
    if not all((a.manifest,a.day,a.out)):p.error("pinned protocol, date and output required")
    doc=validate(a.manifest.read_bytes())
    # Fail before any requests if cutoff was missed.
    timing(a.day,doc,datetime.now(UTC))
    a.out.mkdir(parents=True,exist_ok=False)
    return run_capture(doc,a.day,a.out)
if __name__=="__main__":raise SystemExit(main())
