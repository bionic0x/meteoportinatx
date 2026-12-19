#!/usr/bin/env python3
"""Separate AROME France standard-model field availability control, not an HD fallback."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.request
from urllib.error import HTTPError
from geo_obs_atmosphere import query, parse, utc, iso, sha, MAX_BYTES, FIELDS

HD="meteofrance_arome_france_hd"
STANDARD="meteofrance_arome_france"
CASES=(
    ("masella","2026-12-10",42.336574,1.90332,"2026-12-09T12:00:00Z","2026-12-10T10:59:25Z","6c3802c3-07c4-44a4-ba36-de0e45dbff7c"),
    ("grandvalira","2026-12-10",42.548617,1.669969,"2026-12-09T12:00:00Z","2026-12-10T10:59:15Z","552f4982-6824-496b-91a6-c554f5411c9e"),
    ("masella","2026-12-12",42.336574,1.90332,"2026-12-11T12:00:00Z","2026-12-12T10:49:26Z","4292d518-4327-449a-9090-2492bb05509e"),
)

def control_url(lat,lon,run):
    return query(HD,lat,lon,run).replace("models="+HD+"&","models="+STANDARD+"&",1)

def acquire(out):
    rows=[]
    for site,day,lat,lon,run,target,fsc in CASES:
        run,t=utc(run),utc(target);url=control_url(lat,lon,run)
        row={"model":STANDARD,"site":site,"date":day,"fsc_id":fsc,"requested_lat":lat,"requested_lon":lon,
             "requested_run_utc":iso(run),"target_utc":iso(t),"request_utc":iso(datetime.now(timezone.utc)),
             "request_url":url,"status":"UNKNOWN","run_provenance":"EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED"}
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO-OBS-arome-control/0.1"}),timeout=15) as response:
                raw=response.read(MAX_BYTES+1)
            if not raw or len(raw)>MAX_BYTES:raise ValueError("response cap")
            name=site+"-"+day+".json";(out/name).write_bytes(raw)
            row.update(raw_filename=name,raw_sha256=sha(raw),raw_bytes=len(raw),acquired_utc=iso(datetime.now(timezone.utc)))
            row.update(parse(raw,run,t,lat,lon))
        except HTTPError as exc:
            row.update(error_type="HTTPError",http_status=exc.code)
        except Exception as exc:
            row["error_type"]=type(exc).__name__
        rows.append(row)
    report={"schema":"geo-obs-arome-cloud-control/0.1","model":STANDARD,"comparison_model":HD,
            "rows":rows,"expected":3,"field_coverage":{f:sum(r.get("fields",{}).get(f,{}).get("status")=="VALID" for r in rows) for f in FIELDS},
            "ledger_eligible":False,"scope":"Field availability diagnostic; separate model identifier, no replacement of HD or original cohort and no skill inference."}
    report["sha256_receipt"]=sha(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("AROME standard",report["field_coverage"])
    return 0 if all("raw_filename" in r for r in rows) else 2

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        from urllib.parse import urlparse,parse_qs
        for site,day,lat,lon,run,t,fsc in CASES:
            q=parse_qs(urlparse(control_url(lat,lon,utc(run))).query)
            assert q["models"]==[STANDARD] and q["run"]==[utc(run).strftime("%Y-%m-%dT%H:%M")]
        print("AROME separate-model URL tests PASS");return 0
    if not a.out:p.error("--out required")
    a.out.mkdir(parents=True,exist_ok=False);return acquire(a.out)
if __name__=="__main__":raise SystemExit(main())
