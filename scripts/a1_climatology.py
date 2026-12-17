#!/usr/bin/env python3
"""A1.5c fixed-period experimental historical hourly references, not normals.

The source hashes are pinned by GEO-07. Refuse changed inputs; no rolling training
period and no future rows. Output is a candidate table, never auto-promoted.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import gzip
import io
import json
import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import nwp_station_probe as p
from ledger_station_evidence import fetch_bytes

ROOT = p.ROOT
UTC = timezone.utc
FIRST, LAST = 2015, 2024
BASE = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/HOR/"
PIN = "docs/datos/geo07-cobertura/metadatos.json"
FIELDS = ("NUM_POSTE","AAAAMMJJHH","LAT","LON","ALTI","T","QT","RR1","QRR1")
VARS = {"temperature_c":"T","precipitation_mm":"RR1"}
MIN_YEARS = 8
MIN_YEAR_COVERAGE = 0.8
ATTRIBUTION = "Météo-France, Données climatologiques de base horaires, Licence Ouverte 2.0"


def num(s):
    try:
        v=float(s)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None


def extract(raw, stations):
    """Retain selected labels including duplicates; reject relocation per row."""
    rows=defaultdict(list)
    ids={s["provider_station_id"]:s for s in stations}
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz, io.TextIOWrapper(gz,encoding="utf-8-sig",errors="strict") as f:
        reader=csv.DictReader(f,delimiter=";")
        if not set(FIELDS)<=set(reader.fieldnames or ()):
            raise ValueError("unrecognized historical MF schema")
        for r in reader:
            sid=r.get("NUM_POSTE")
            label=r.get("AAAAMMJJHH") or ""
            if sid not in ids or not "2015010100"<=label<"2025010100":
                continue
            t=datetime.strptime(label,"%Y%m%d%H").replace(tzinfo=UTC)
            if not FIRST<=t.year<=LAST or any(r[k] is None for k in FIELDS):
                raise ValueError("invalid historical row")
            rows[(sid,t)].append({k:r[k] for k in FIELDS})
    return rows


def summarize(rows,stations):
    """Month × UTC label hour; equal weight to eligible year means.

    T at label t, RR1 preceding hour ending at t. Do not mix their windows.
    Each year/month/hour requires at least 80% of calendar labels (leap-aware).
    A cell requires at least 8 of 10 eligible years; missing is not zero.
    """
    lookup={s["provider_station_id"]:s for s in stations}
    buckets=defaultdict(list)
    counts=Counter()
    for (sid,t),rr in sorted(rows.items()):
        s=lookup[sid]
        if len(rr)!=1:
            counts["duplicate_labels"]+=1
            continue
        r=rr[0]
        loc=[num(r[k]) for k in ("LAT","LON","ALTI")]
        if any(v is None for v in loc) or p.distance_m(loc,(s["lat"],s["lon"]))>25 or abs(loc[2]-s["alt_m"])>2:
            counts["location_conflicts"]+=1
            continue
        for var,field in VARS.items():
            val=num(r[field])
            if r["Q"+field].strip() not in ("0","1") or val is None or (field=="RR1" and val<0):
                counts[var+"_excluded"]+=1
                continue
            buckets[(sid,var,t.month,t.hour,t.year)].append(val)
            counts[var+"_qc_pass"]+=1
    cells=[]
    for sid,s in sorted(lookup.items()):
        for var in VARS:
            for month in range(1,13):
                for hour in range(24):
                    annual=[]
                    for year in range(FIRST,LAST+1):
                        vals=buckets.get((sid,var,month,hour,year),[])
                        expected=calendar.monthrange(year,month)[1]
                        if len(vals)>=math.ceil(expected*MIN_YEAR_COVERAGE):
                            annual.append({"year":year,"n":len(vals),"expected":expected,
                                           "mean":statistics.fmean(vals),"median":statistics.median(vals),
                                           "p_ge_1":sum(v>=1 for v in vals)/len(vals) if var=="precipitation_mm" else None,
                                           "p_ge_5":sum(v>=5 for v in vals)/len(vals) if var=="precipitation_mm" else None})
                    ok=len(annual)>=MIN_YEARS
                    cells.append({"station_id":s["station_id"],"variable":var,"month":month,"label_hour_utc":hour,
                                  "eligible_years":len(annual),"n":sum(a["n"] for a in annual),
                                  "status":"CANDIDATE" if ok else "INSUFFICIENT_COVERAGE",
                                  "mean":statistics.fmean(a["mean"] for a in annual) if ok else None,
                                  "median_of_year_medians":statistics.median(a["median"] for a in annual) if ok else None,
                                  "p_ge_1":statistics.fmean(a["p_ge_1"] for a in annual) if ok and var=="precipitation_mm" else None,
                                  "p_ge_5":statistics.fmean(a["p_ge_5"] for a in annual) if ok and var=="precipitation_mm" else None,
                                  "annual":annual})
    return cells,dict(sorted(counts.items()))


def build(get=fetch_bytes, now=p.clock, root=ROOT):
    root=Path(root)
    stations=p.select_stations(root)
    pinned=(root/PIN).read_bytes()
    expected=json.loads(pinned)["fuentes"]["Météo-France HOR"]["ficheros"]
    rows=defaultdict(list)
    receipts=[]
    for dept in ("09","66"):
        for period in ("2010-2019","previous-2020-2024"):
            name=f"H_{dept}_{period}.csv.gz"
            url=BASE+name
            raw=get(url)
            digest=p.sha256(raw)
            if digest!=expected[name]:
                raise ValueError(f"GEO-07 pinned source changed: {name}; actual SHA256 {digest}")
            selected=extract(raw,[s for s in stations if s["provider_station_id"].startswith(dept)])
            for key,rr in selected.items():
                rows[key].extend(rr)
            receipts.append({"url":url,"sha256":digest,"bytes":len(raw),"selected_labels":len(selected),
                             "acquired_at":p.iso(now())})
    cells,counts=summarize(rows,stations)
    return {"kind":"A1_HOURLY_CLIMATOLOGY_CANDIDATE","schema":1,"generated_at":p.iso(now()),
            "training_start":"2015-01-01T00:00:00Z","training_end_exclusive":"2025-01-01T00:00:00Z",
            "source_pin_sha256":p.sha256(pinned),"catalog_sha256":p.sha256((root/p.CATALOG).read_bytes()),
            "sources":receipts,"attribution":ATTRIBUTION,"counts":counts,
            "station_count":len(stations),"cells":cells,"eligible_cells":sum(c["status"]=="CANDIDATE" for c in cells),
            "candidate_only":True,"homogeneity_certified":False,"campaign_started":False,
            "method":"equal-year means; annual month/hour coverage >=80%; >=8 years; QC0/1; current location tolerance 25m/2m"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    a=parser.parse_args()
    if a.out.exists() or a.out.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("new output outside checkout required")
    report=build()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(json.dumps({k:v for k,v in report.items() if k!="cells"},ensure_ascii=False))
    print(json.dumps({"sha256":p.sha256(a.out.read_bytes()),"cells":len(report["cells"]),"eligible_cells":report["eligible_cells"]}))
    return 0 if report["eligible_cells"] else 2


if __name__=="__main__":
    raise SystemExit(main())
