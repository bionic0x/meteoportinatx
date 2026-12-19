#!/usr/bin/env python3
"""Extract explicitly labelled 24h fresh snowfall observations from frozen SMA bulletin."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import regional_grid_sma as sma
import regional_grid_sma_replay as audit

UTC=dt.timezone.utc
LABEL="Gruixos de neu nova dels darrers dies (de les últimes 24h mesurat a les 06:00h UTC)"
def extract(raw,captured):
    p=audit.Bulletin();p.feed(raw.decode("utf-8","replace"))
    if sum(t==LABEL for t in p.text)!=1:raise ValueError("unverified accumulation semantics")
    issues=[re.fullmatch(r"Elaborat el (\d{2}/\d{2}/\d{4} \d{2}:\d{2}), vàlid fins el \d{2}/\d{2}/\d{4}",t) for t in p.text]
    issues=[m[1] for m in issues if m]
    if len(issues)!=1:raise ValueError("unverified bulletin issue")
    issue=dt.datetime.strptime(issues[0],"%d/%m/%Y %H:%M")
    # Bulletin issue zone not asserted. Capture is independently timestamped UTC.
    tables=[]
    for table in sma.tables(raw):
        if table and len(table[0])>1 and table[0][0]=="" and all(re.fullmatch(r"\d{2}/\d{2}/\d{4}",x) for x in table[0][1:]):
            tables.append(table)
    if len(tables)!=1:raise ValueError("ambiguous snowfall table")
    table=tables[0]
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
def replay(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-sma-capture/1":raise ValueError("unexpected source")
    rec=m["bulletin"]
    raw=audit.verified(src,rec)
    captured=dt.datetime.fromisoformat(rec["retrieved_utc"])
    if captured.utcoffset()!=dt.timedelta(0):raise ValueError("UTC capture required")
    r=extract(raw,captured)
    report={"schema":"regional-sma-bulletin/1","producer":"Servei Meteorològic Nacional d'Andorra",
            "source_url":rec["source_url"],"source_sha256":rec["sha256"],
            "source_manifest_sha256":hashlib.sha256(mr).hexdigest(),**r}
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({**report,"observations":len(r["observations"]),
        "zeros":sum(x["value"]==0 for x in r["observations"]),
        "positive":sum(x["value"]>0 for x in r["observations"])},ensure_ascii=False))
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
    p.add_argument("--source",type=Path,default=Path("sma"))
    p.add_argument("--out",type=Path,default=Path("regional-sma-bulletin"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:replay(a.source,a.out)
