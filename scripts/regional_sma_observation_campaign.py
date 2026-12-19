#!/usr/bin/env python3
"""Bounded December 2026 SMA public bulletin observation campaign.

Parser reused from the validated experimental SMA bulletin adapter (PR #319).
No forecasts, credentials, operational publication or observation admission.
"""
import argparse
import datetime as dt
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import urllib.request

MAX_BYTES=4*1024*1024
URL="https://www.meteo.ad/estatneu"
FIRST=dt.date(2026,12,19)
LAST=dt.date(2026,12,26)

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


class Bulletin(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.suppressed=0;self.text=[];self.links=[];self.scripts=[];self.embeds=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style"):self.suppressed+=1
        if tag=="script" and a.get("src"):self.scripts.append(a["src"])
        if tag=="a" and a.get("href"):self.links.append(a["href"])
        if tag in ("iframe","embed","object","img"):
            self.embeds.append({"tag":tag,**{k:a[k] for k in ("src","data","alt","title") if k in a}})
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.suppressed=max(0,self.suppressed-1)
    def handle_data(self,data):
        t=" ".join(data.split())
        if not self.suppressed and t:self.text.append(t)


UTC=dt.timezone.utc
LABEL="Gruixos de neu nova dels darrers dies (de les últimes 24h mesurat a les 06:00h UTC)"
def extract(raw,captured):
    p=Bulletin();p.feed(raw.decode("utf-8","replace"))
    if sum(t==LABEL for t in p.text)!=1:raise ValueError("unverified accumulation semantics")
    issues=[re.fullmatch(r"Elaborat el (\d{2}/\d{2}/\d{4} \d{2}:\d{2}), vàlid fins el \d{2}/\d{2}/\d{4}",t) for t in p.text]
    issues=[m[1] for m in issues if m]
    if len(issues)!=1:raise ValueError("unverified bulletin issue")
    issue=dt.datetime.strptime(issues[0],"%d/%m/%Y %H:%M")
    # Bulletin issue zone not asserted. Capture is independently timestamped UTC.
    candidates=[]
    for table in tables(raw):
        if table and len(table[0])>1 and table[0][0]=="" and all(re.fullmatch(r"\d{2}/\d{2}/\d{4}",x) for x in table[0][1:]):
            candidates.append(table)
    if len(candidates)!=1:raise ValueError("ambiguous snowfall table")
    table=candidates[0]
    dates=[dt.datetime.strptime(d,"%d/%m/%Y").date() for d in table[0][1:]]
    if dates!=sorted(set(dates)) or any(d>issue.date() for d in dates):raise ValueError("invalid bulletin dates")
    seen=set();rows=[];missing=0
    for row in table[1:]:
        if len(row)!=len(table[0]) or not row[0] or row[0] in seen:raise ValueError("invalid or duplicate station row")
        seen.add(row[0])
        for day,value in zip(dates,row[1:]):
            end=dt.datetime.combine(day,dt.time(6),UTC)
            if end>captured:raise ValueError("future observation")
            m=re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*cm",value)
            if not m:
                if value in ("","-","—"):missing+=1;continue
                raise ValueError("unrecognized snowfall unit or value")
            v=float(m[1].replace(",","."))
            if not 0<=v<=300:raise ValueError("out-of-range snowfall")
            rows.append({"station_label":row[0],"station_id":None,"location":None,
                "target":"observed_new_snowfall","unit":"cm","value":v,
                "valid_from":(end-dt.timedelta(days=1)).isoformat(),"valid_to":end.isoformat(),
                "captured_at":captured.isoformat(),"qc":"OFFICIAL_BULLETIN_QC_UNSPECIFIED",
                "pairing_state":"BLOCKED_STATION_IDENTITY_AND_REPRESENTATIVENESS"})
    return {"issue_as_printed":issues[0],"station_count":len(seen),"missing_cells":missing,
            "observations":rows,"paired_forecasts":0,"calibrated":False}

def capture(out):
    started=dt.datetime.now(UTC)
    if not FIRST<=started.date()<=LAST:
        print("Outside December 2026 campaign; no network request")
        return 0
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"regional-sma-campaign/1","requested_utc":started.isoformat(),
            "producer":"Servei Meteorològic Nacional d'Andorra","source_url":URL,
            "state":"UNKNOWN","admitted_observations":0,"calibrated":False}
    try:
        raw,url=fetch(URL)
        retrieved=dt.datetime.now(UTC)
        (out/"estatneu.html").write_bytes(raw)
        report.update(source_url=url,file="estatneu.html",source_sha256=hashlib.sha256(raw).hexdigest(),
                      retrieved_utc=retrieved.isoformat())
        result=extract(raw,retrieved)
        report.update(result,state="RAW_OBSERVATION_CANDIDATES")
    except Exception as exc:
        report["error"]=str(exc)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({**report,"observations":len(report.get("observations",[]))},ensure_ascii=False))
    return 0 if report["state"]=="RAW_OBSERVATION_CANDIDATES" else 2

def selftest():
    raw=("<p>Elaborat el 18/12/2026 16:00, vàlid fins el 19/12/2026</p><p>"+LABEL+"</p>"+
         "<table><tr><th></th><th>18/12/2026</th></tr><tr><td>Sorteny</td><td>0 cm</td></tr></table>").encode()
    r=extract(raw,dt.datetime(2026,12,19,tzinfo=UTC))
    assert r["observations"][0]["value"]==0
    assert r["observations"][0]["valid_from"]=="2026-12-17T06:00:00+00:00"
    assert r["paired_forecasts"]==0
    for bad in (raw.replace(b"0 cm",b"0 mm"),raw.replace(LABEL.encode(),b"other")):
        try:extract(bad,dt.datetime(2026,12,19,tzinfo=UTC))
        except ValueError:pass
        else:raise AssertionError("invalid semantics accepted")
    print("SMA bulletin observation selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-sma-campaign"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(capture(a.out))
