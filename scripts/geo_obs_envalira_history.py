#!/usr/bin/env python3
"""Bounded public historical SMA capture; raw observations, no unit inference."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode

from regional_grid_sma import fetch, tables, URL
from regional_grid_sma_stations import parse

STATION="99130027"
WINDOWS=(("pilot","2026-12-01","2026-12-18"),("winter_2023","2023-11-01","2024-04-30"),
         ("winter_2024","2024-11-01","2025-04-30"),("winter_2025","2025-11-01","2026-04-30"))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def url(start,end):
    return URL+"?"+urlencode([("estacio",STATION),("dia_desde",start.day),("mes_desde",start.month),("any_desde",start.year),
        ("mesura",0),("dades","neu"),("dades","prec_total"),("dia_hasta",end.day),("mes_hasta",end.month),("any_hasta",end.year)])


def inspect(raw,start,end):
    """Retain the provider's unknown numeric suffix; do not treat as a QC flag."""
    found=[]
    for table in tables(raw):
        rows=[];headers=[]
        for row in table:
            if not row:
                continue
            m=re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d+))?",row[0])
            if not m:
                headers.append(row)
                continue
            try:
                d=dt.date(int(m[3]),int(m[1]),int(m[2]))
            except ValueError:
                return {"state":"INVALID_DATE"}
            if not start<=d<=end or len(row)!=7:
                return {"state":"UNEXPECTED_DATE_OR_SCHEMA"}
            rows.append({"date":d.isoformat(),"date_label":row[0],"date_suffix":m[4],"cells":row})
        if rows:
            found.append({"headers":headers,"rows":rows})
    if len(found)!=1:
        return {"state":"AMBIGUOUS_OR_NO_DAILY_TABLE","tables_found":len(found)}
    table=found[0];rows=table["rows"];dates=[r["date"] for r in rows]
    if len(set(dates))!=len(dates):
        return {"state":"DUPLICATE_DATES","table":table}
    return {"state":"RAW_DAILY_ROWS","count":len(rows),"table":table,"latest_date":max(dates),
        "latest_row":max(rows,key=lambda x:x["date"]),"snow_unit_state":"UNRESOLVED",
        "qc_state":"SOURCE_DATABASE_UNDER_VALIDATION","date_suffix_state":"UNKNOWN_PROVIDER_ANNOTATION",
        "date_format_state":"ENGLISH_MDY_CONFLICTS_WITH_DISPLAY_HEADER",
        "observation_interval_state":"UNRESOLVED","initialization_state":"UNKNOWN",
        "snow_nonblank_rows":sum(bool(r["cells"][4]) for r in rows),
        "hour_nonblank_rows":sum(bool(r["cells"][2]) for r in rows),
        "suffix_rows":sum(r["date_suffix"] is not None for r in rows)}


def capture(out):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"geo-obs-envalira-history/1","station_id":STATION,"source":"Servei Meteorològic Nacional d'Andorra",
            "started_utc":stamp(),"windows":[],"station_metadata":{},"ledger_eligible":False,
            "physical_validation":False,"admissible_pairs":0,"snow_unit_state":"UNRESOLVED",
            "qc_state":"SOURCE_DATABASE_UNDER_VALIDATION","time_support":"DAILY_LABEL_ONLY"}
    try:
        raw,actual=fetch("https://www.meteo.ad/en/stations/"+STATION)
        (out/"station.html").write_bytes(raw)
        report["station_metadata"]={"source_url":actual,"file":"station.html","sha256":digest(raw),
            "parsed":parse(raw,"Envalira Antenes",STATION,(42.5330,1.7168,2510))}
    except Exception as exc:
        report["station_metadata"]={"error_type":type(exc).__name__}
    for key,first,last in WINDOWS:
        s,e=dt.date.fromisoformat(first),dt.date.fromisoformat(last)
        r={"key":key,"start":first,"end":last,"requested_utc":stamp(),"expected_dates":(e-s).days+1}
        try:
            raw,actual=fetch(url(s,e));name=key+".html"
            (out/name).write_bytes(raw)
            r.update(source_url=actual,file=name,sha256=digest(raw),bytes=len(raw))
            r.update(inspect(raw,s,e))
            if r.get("state")=="RAW_DAILY_ROWS":
                r["coverage_dates_fraction"]=r["count"]/r["expected_dates"]
        except Exception as exc:
            r.update(state="UNAVAILABLE",error_type=type(exc).__name__)
        r["retrieved_utc"]=stamp();report["windows"].append(r);time.sleep(1)
    report["raw_daily_rows"]=sum(r.get("count",0) for r in report["windows"] if r.get("state")=="RAW_DAILY_ROWS")
    report["status"]="RAW_SOURCE_ROWS" if report["raw_daily_rows"] else "NO_DAILY_ROWS"
    report["sha256_receipt"]=digest(json.dumps(report,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode())
    (out/"manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    print(report["status"],report["raw_daily_rows"],[(r["key"],r.get("state"),r.get("count")) for r in report["windows"]])
    return 0 if report["raw_daily_rows"] else 2


def selftest():
    from urllib.parse import parse_qs,urlsplit
    start=dt.date(2026,12,1);end=dt.date(2026,12,18)
    q=parse_qs(urlsplit(url(start,end)).query)
    assert q["estacio"]==[STATION] and q["dades"]==["neu","prec_total"]
    r=inspect(b"<table><tr><th>Date</th><th>New snow depth (cm)</th></tr><tr><td>12/15/2026 1</td><td></td><td></td><td></td><td>0.23</td><td></td><td>0.0</td></tr></table>",start,end)
    assert r["count"]==1 and r["snow_unit_state"]=="UNRESOLVED" and r["table"]["rows"][0]["cells"][4]=="0.23" and r["suffix_rows"]==1 and r["snow_nonblank_rows"]==1 and r["hour_nonblank_rows"]==0
    print("SMA raw date/label and station request contract PASS")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path);p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.out:p.error("--out required")
        raise SystemExit(capture(a.out))
