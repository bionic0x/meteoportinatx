#!/usr/bin/env python3
"""One bounded retry of the three transport failures in run 50518935431."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.request
from urllib.error import HTTPError

from geo_obs_atmosphere import query, parse, utc, iso, sha, MAX_BYTES, FIELDS

ORIGINAL_ZIP="bd248ede5552b414da339331a8b19c2d21461bedbaa3166ef0facebbb18891bd"
CASES=(
    ("ecmwf_ifs025","masella","2026-12-10","6c3802c3-07c4-44a4-ba36-de0e45dbff7c",42.336574,1.90332,"2026-12-09T12:00:00Z","2026-12-10T10:59:25Z","3afa47a2a83246857141554c23362681f8d9700adad550644fbe94abb62819e0"),
    ("icon_eu","grandvalira","2026-12-12","e1d2213b-4871-4e18-9581-8fa5ba562093",42.548617,1.669969,"2026-12-11T12:00:00Z","2026-12-12T10:49:14Z","7ce529b2aadc583d9e942bcc303b1973243d644722922d623ff57aed1eff86e7"),
    ("meteofrance_arome_france_hd","masella","2026-12-12","4292d518-4327-449a-9090-2492bb05509e",42.336574,1.90332,"2026-12-11T12:00:00Z","2026-12-12T10:49:26Z","162b10d821c0bdb94cfe5a034fc7c6eb9fd66db19b2d1ef89d162f8d849a6ccf"),
)

def acquire(out):
    rows=[]
    for model,site,day,fsc,lat,lon,run,target,pin in CASES:
        run,t=utc(run),utc(target);url=query(model,lat,lon,run)
        row={"model":model,"site":site,"date":day,"cohort":"holdout","fsc_id":fsc,
             "requested_lat":lat,"requested_lon":lon,"requested_run_utc":iso(run),"target_utc":iso(t),
             "original_receipt_sha256":pin,"original_status":"UNKNOWN_URLError",
             "run_provenance":"EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED",
             "historical_availability_utc":None,"request_utc":iso(datetime.now(timezone.utc)),
             "request_url":url,"status":"UNKNOWN"}
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO-OBS-retry/0.1"}),timeout=15) as response:
                raw=response.read(MAX_BYTES+1)
            if not raw or len(raw)>MAX_BYTES:
                raise ValueError("response cap")
            name=f"{model}-{site}-{day}.json";(out/name).write_bytes(raw)
            row.update(raw_filename=name,raw_sha256=sha(raw),raw_bytes=len(raw),acquired_utc=iso(datetime.now(timezone.utc)))
            row.update(parse(raw,run,t,lat,lon))
        except HTTPError as exc:
            row.update(error_type="HTTPError",http_status=exc.code)
        except Exception as exc:
            row["error_type"]=type(exc).__name__
        rows.append(row)
    report={"schema":"geo-obs-atmosphere-transport-retry/0.1","source_run":50518935431,
            "source_archive_sha256":ORIGINAL_ZIP,"rows":rows,"expected":3,
            "transport_recovered":sum("raw_filename" in r for r in rows),
            "field_coverage":{f:sum(r.get("fields",{}).get(f,{}).get("status")=="VALID" for r in rows) for f in FIELDS},
            "ledger_eligible":False,"scope":"Only three original transport failures; same URLs and cycles, no replacement of existing evidence, no imputation or fallback."}
    report["sha256_receipt"]=sha(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("transport",report["transport_recovered"],"/3",report["field_coverage"])
    return 0 if report["transport_recovered"]==3 and all(report["field_coverage"][f]==3 for f in FIELDS[1:]) else 2

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:
        from datetime import timedelta
        assert len({(x[0],x[1],x[2]) for x in CASES})==3
        for model,site,day,fsc,lat,lon,run,t,pin in CASES:
            target=utc(t)
            assert utc(run)==(target-timedelta(days=1)).replace(hour=12,minute=0,second=0,microsecond=0)
            assert target.date().isoformat()==day and len(pin)==64
            assert "run=" in query(model,lat,lon,utc(run))
        print("Pinned three-case retry tests PASS");return 0
    if not a.out:p.error("--out required")
    a.out.mkdir(parents=True,exist_ok=False)
    return acquire(a.out)

if __name__=="__main__":raise SystemExit(main())
