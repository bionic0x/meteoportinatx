#!/usr/bin/env python3
"""WFJ_MOD v7 independent source acquisition, SMET/SNO header and support audit."""
import argparse,json,collections
from pathlib import Path
from datetime import datetime
from urllib.request import Request,build_opener,urlopen
from urllib.parse import urlsplit
from geo_obs_caaml_inventory import OfficialRedirect,allowed
from geo_obs_spatial_operator import canonical,sha

ROOT="https://www.envidat.ch/dataset/38112bee-f865-4b29-ba19-47a99ba78833/resource/"
URLS={"wfj_optimaldataset_v7.smet":ROOT+"3074d1dc-6083-4025-9ac4-484cfa88658b/download/wfj_optimaldataset_v7.smet",
 "iowfjref.ini":ROOT+"8d201858-fba9-449c-b41b-4e49624fa6cc/download/iowfjref.ini",
 "wfj2.sno":ROOT+"ec0609f1-42fa-4a20-945e-6809bb15a8a0/download/wfj2.sno"}
CAP=100_000_000

def parse(raw):
    lines=raw.decode("utf-8-sig").splitlines()
    if not lines[0].startswith("SMET ") or "ASCII" not in lines[0]:raise ValueError("SMET signature")
    header={};i=lines.index("[DATA]")
    for line in lines[1:i]:
        if "=" in line and not line.lstrip().startswith("#"):
            k,v=line.split("=",1);header[k.strip()]=v.strip()
    fields=header["fields"].split();rows=[]
    if not fields or len(set(fields))!=len(fields):raise ValueError("SMET fields")
    for line in lines[i+1:]:
        if not line.strip() or line.lstrip().startswith("#"):continue
        row=line.split()
        if len(row)!=len(fields):raise ValueError("SMET row width")
        rows.append(row)
    return header,fields,rows

def inventory(raw):
    head,fields,rows=parse(raw);res={"header":head,"fields":fields,"rows":len(rows),"first_rows":rows[:2],"last_rows":rows[-2:]}
    if "timestamp" in fields and rows:
        ix=fields.index("timestamp");ts=[datetime.fromisoformat(r[ix]) for r in rows];steps=collections.Counter((b-a).total_seconds() for a,b in zip(ts,ts[1:]))
        res.update(first=ts[0].isoformat(),last=ts[-1].isoformat(),cadence_counts={str(k):v for k,v in sorted(steps.items())})
    return res

def run(out):
    out.mkdir(exist_ok=False);opener=build_opener(OfficialRedirect());rows=[]
    meta_url="https://api.datacite.org/dois/10.16904/1"
    with urlopen(Request(meta_url,headers={"User-Agent":"MeteoPortinatx research","Accept":"application/vnd.api+json"}),timeout=30) as r:
        if urlsplit(r.geturl()).hostname!="api.datacite.org":raise ValueError("metadata host")
        meta=r.read(1_000_001)
    if len(meta)>1_000_000:raise ValueError("metadata cap")
    d=json.loads(meta)["data"];rights=d["attributes"].get("rightsList",[])
    if d["id"]!="10.16904/1" or not any("odbl" in str(x).lower() for x in rights):raise ValueError("DOI/licence")
    (out/"datacite.json").write_bytes(meta)
    for name,url in URLS.items():
        row={"name":name,"url":url,"status":"UNKNOWN"}
        try:
            with opener.open(Request(url,headers={"User-Agent":"MeteoPortinatx research"}),timeout=90) as r:
                if not allowed(r.geturl()):raise ValueError("source host")
                raw=r.read(CAP+1)
            if len(raw)>CAP:raise ValueError("byte cap")
            (out/name).write_bytes(raw);row.update(bytes=len(raw),sha256=sha(raw),status="CAPTURED")
            if name.endswith((".smet",".sno")):row["inventory"]=inventory(raw)
        except Exception as exc:row.update(error_type=type(exc).__name__,reason=str(exc)[:240],http_status=getattr(exc,"code",None))
        rows.append(row)
    (out/"LICENSE.txt").write_text("Wever, N. (2017), WFJ_MOD v7, EnviDat DOI 10.16904/1. ODbL 1.0 and database contents licence: preserve original notices. https://opendatacommons.org/licenses/odbl/1-0/\n")
    r={"schema":"geo-obs-wfj-mod-v7-capture/0.1","doi":"10.16904/1","metadata_sha256":sha(meta),"rights":rights,"files":rows,
        "operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Version 7 corrects lysimeter time alignment to UTC+1. Inspect header and official config before assigning field units, phase, accumulation/support. No measured-state imputation, model skill or retrospective forecast claim."]}
    r["sha256_receipt"]=sha(canonical(r));(out/"receipt.json").write_text(json.dumps(r,allow_nan=False)+"\n")
    print("WFJ_MOD",rows)

def self_test():
    d=inventory(b"SMET 1.1 ASCII\n[HEADER]\nfields = timestamp TA\n[DATA]\n2016-01-01T00:00 270\n2016-01-01T00:30 271\n")
    assert d["rows"]==2 and d["cadence_counts"]=={"1800.0":1}

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    run(a.out)
if __name__=="__main__":main()
