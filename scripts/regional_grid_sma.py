#!/usr/bin/env python3
"""SMA/FEDA current daily observation capture; preserve ambiguous snow semantics."""
import argparse
import datetime as dt
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode,urlsplit
import urllib.request
from contraste_sma_andorra import ESTACIONES,URL

UTC=dt.timezone.utc
STATIONS={**ESTACIONES,"99130017":("Vall del Riu - FEDA",None,None,None)}
MAX_BYTES=4*1024*1024

def fetch(url):
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx research"})
    with urllib.request.urlopen(req,timeout=45) as r:
        if urlsplit(r.geturl()).hostname not in ("meteo.ad","www.meteo.ad"):
            raise ValueError("unexpected source host")
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("response size limit")
        return raw,r.geturl()

def clean(s):
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s))).strip()

def tables(raw):
    text=raw.decode("utf-8","replace")
    return [[ [clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>",row,re.S|re.I)]
              for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>",table,re.S|re.I)]
            for table in re.findall(r"<table\b[^>]*>(.*?)</table>",text,re.S|re.I)]

def inspect(raw,start,end):
    candidates=[]
    for table in tables(raw):
        dated=[];headers=[]
        for row in table:
            if not row:continue
            match=re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})",row[0])
            if not match:
                headers.append(row);continue
            try:d=dt.date(int(match[3]),int(match[1]),int(match[2]))
            except ValueError:continue
            if start<=d<=end:dated.append({"date":d.isoformat(),"cells":row})
        if dated:candidates.append({"headers":headers,"rows":dated})
    if len(candidates)!=1:return {"state":"AMBIGUOUS_OR_NO_DAILY_TABLE","tables_found":len(candidates)}
    table=candidates[0];dates=[r["date"] for r in table["rows"]]
    if len(set(dates))!=len(dates):return {"state":"DUPLICATE_DATES","table":table}
    return {"state":"RAW_DAILY_ROWS","count":len(dates),"latest_date":max(dates),
            "latest_row":max(table["rows"],key=lambda r:r["date"]),"table":table,
            "snow_unit_state":"UNRESOLVED","qc_state":"SOURCE_DATABASE_UNDER_VALIDATION",
            "observation_interval_state":"UNRESOLVED","initialization_state":"UNKNOWN"}

def main(out):
    out.mkdir(parents=True,exist_ok=False)
    begun=dt.datetime.now(UTC);end=begun.date();start=end-dt.timedelta(days=7)
    report={"schema":"regional-sma-capture/1","producer":"Servei Meteorològic Nacional d'Andorra",
            "started_utc":begun.isoformat(),"requested_dates":[start.isoformat(),end.isoformat()],
            "stations":{},"actual_initial_pack":None,"calibrated":False,
            "note":"Raw daily tables only. Earlier research inferred meters for neu despite a cm/new-snow label. No unit, snow target, QC or interval conversion here. FEDA stations are retrieved through SMA, not an independent FEDA archive."}
    for sid,(name,z,*_) in STATIONS.items():
        rec={"name":name,"inventory_elevation_m":z,"state":"UNKNOWN","requested_utc":dt.datetime.now(UTC).isoformat()}
        report["stations"][sid]=rec
        q=[("estacio",sid),("dia_desde",start.day),("mes_desde",start.month),("any_desde",start.year),
           ("mesura",0),("dades","neu"),("dades","prec_total"),
           ("dia_hasta",end.day),("mes_hasta",end.month),("any_hasta",end.year)]
        url=URL+"?"+urlencode(q)
        try:
            raw,actual=fetch(url);filename=sid+".html";(out/filename).write_bytes(raw)
            rec.update(file=filename,source_url=actual,sha256=hashlib.sha256(raw).hexdigest())
            rec.update(inspect(raw,start,end))
        except Exception as exc:rec["error"]=str(exc)
        rec["retrieved_utc"]=dt.datetime.now(UTC).isoformat();time.sleep(1)
    # Official bulletin includes explicit recent fresh-snow observation windows.
    bulletin={"requested_utc":dt.datetime.now(UTC).isoformat()}
    try:
        raw,url=fetch("https://www.meteo.ad/estatneu");(out/"estatneu.html").write_bytes(raw)
        bulletin.update(source_url=url,file="estatneu.html",sha256=hashlib.sha256(raw).hexdigest(),
                        tables=tables(raw),state="RAW_HTML")
    except Exception as exc:bulletin.update(state="UNKNOWN",error=str(exc))
    bulletin["retrieved_utc"]=dt.datetime.now(UTC).isoformat();report["bulletin"]=bulletin
    report["captured_stations"]=sum(r["state"]=="RAW_DAILY_ROWS" for r in report["stations"].values())
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={**report,"stations":{sid:{k:v for k,v in r.items() if k!="table"} for sid,r in report["stations"].items()},
             "bulletin":{k:v for k,v in bulletin.items() if k!="tables"}}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))
    return bool(report["captured_stations"])

def selftest():
    raw=b"<table><tr><th>Date</th><th>Snow cm</th></tr><tr><td>12/19/2026</td><td>0.23</td></tr></table>"
    d=dt.date(2026,12,19)
    r=inspect(raw,d,d)
    assert r["count"]==1 and r["latest_row"]["cells"][1]=="0.23"
    assert r["snow_unit_state"]=="UNRESOLVED"
    assert inspect(raw+raw,d,d)["state"]=="AMBIGUOUS_OR_NO_DAILY_TABLE"
    print("SMA raw observation selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-sma-evidence"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
