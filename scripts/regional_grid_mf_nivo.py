#!/usr/bin/env python3
"""Archive official French nivo-meteorological observations; schema discovery only."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import urllib.request

DATASET="https://www.data.gouv.fr/api/1/datasets/archive-reseau-nivo-meteorologique/"
RESOURCE_ID="1e4c56ff-dce5-4db7-b013-29ecbce16e2c"
DOC="https://confluence-meteofrance.atlassian.net/wiki/spaces/OpenDataMeteoFrance/pages/888143886/Observations%2Bin%2Bsitu"
MAX_BYTES=25*1024*1024
STATIONS={"66067402":"Puigmal","66124402":"Font-Romeu Galinera","66004401":"Les Angles",
          "66147402":"Porté-Puymorens","66082400":"Formiguère altitude",
          "66082004":"Formiguères","66188401":"Saint-Pierre-dels-Forcats",
          "66204400":"Canigou","09032403":"Ax Saquet","09070400":"Beille","09285400":"Port d'Aula"}
ID_NAMES=("num_poste","numer_sta","id_station","numero_station","station_id","poste","id","station")
TIME_NAMES=("date","datetime","aaaammjjhh","date_obs","date_heure","time","timestamp","validity_time")
def digest(b):return hashlib.sha256(b).hexdigest()
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx research"})
    with urllib.request.urlopen(req,timeout=90) as r:
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("archive size limit")
        return raw,r.geturl()
def fieldname(s):return re.sub(r"[^a-z0-9_]","",s.strip().lower())
def inspect(raw):
    stream=io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(raw)),encoding="utf-8-sig")
    first=stream.readline()
    delimiter=max((";",",","\t"),key=first.count)
    if first.count(delimiter)<2:raise ValueError("unknown delimited schema")
    headers=next(csv.reader([first],delimiter=delimiter))
    names={fieldname(s):s for s in headers}
    sid=next((names[x] for x in ID_NAMES if x in names),None)
    time=next((names[x] for x in TIME_NAMES if x in names),None)
    reader=csv.DictReader(stream,fieldnames=headers,delimiter=delimiter)
    counts=Counter(); selected={s:[] for s in STATIONS};nonnull=Counter();sample=None;ids=Counter()
    for r in reader:
        if None in r:raise ValueError("malformed csv row")
        counts["rows"]+=1
        if sample is None:sample=r
        for k,v in r.items():
            if v is not None and v.strip() not in ("","mq","NA","NaN"):nonnull[k]+=1
        if sid:
            s=r.get(sid,"").strip()
            ids[s]+=1
            if s in selected:selected[s].append(r)
    return {"columns":headers,"delimiter":delimiter,"station_field":sid,"time_field":time,
            "rows":counts["rows"],"nonempty_by_column":dict(nonnull),"first_row":sample,
            "distinct_station_ids":len(ids),"station_id_examples":ids.most_common(15),
            "selected":selected}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    report={"schema":"regional-mf-nivo-capture/1","state":"UNKNOWN","producer":"Météo-France",
            "license":"Licence Ouverte 2.0","dataset":DATASET,"documentation":DOC,
            "started_utc":datetime.now(timezone.utc).isoformat(),"actual_initial_pack":None,
            "note":"Preserve source values and schema only. No assumed units, observation QC, time basis or station equivalence. Archive of partner station observations, not the simulated nivological dataset."}
    try:
        meta,mu=get(DATASET);(out/"dataset.json").write_bytes(meta)
        report.update(metadata_url=mu,metadata_sha256=digest(meta))
        resources=json.loads(meta)["resources"]
        candidates=[r for r in resources if r.get("id")==RESOURCE_ID and str(r.get("title","")).strip().lower()=="nivo_2026"]
        if len(candidates)!=1:raise ValueError("expected unique official 2026 resource")
        r=candidates[0];report["resource"]={k:r.get(k) for k in ("id","title","url","last_modified","format")}
        raw,url=get(r["url"]);(out/"nivo_2026.csv.gz").write_bytes(raw)
        report.update(source_url=url,source_sha256=digest(raw))
        result=inspect(raw)
        selected=result.pop("selected")
        (out/"selected_raw_rows.json").write_text(json.dumps(selected,ensure_ascii=False,allow_nan=False)+"\n")
        report.update(result,selected_counts={k:len(v) for k,v in selected.items()},
                      selected_ids=STATIONS,
                      selected_first_rows={k:v[0] for k,v in selected.items() if v},
                      selected_last_rows={k:v[-1] for k,v in selected.items() if v},
                      state="CAPTURED")
    except Exception as e:report["error"]=str(e)
    report["retrieved_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
    return report["state"]=="CAPTURED"
def selftest():
    raw=gzip.compress(b"NUM_POSTE;DATE;NEIGETOT;QNEIGETOT\n66124402;20261219;12;1\n123;20261219;;\n")
    r=inspect(raw)
    assert r["rows"]==2 and len(r["selected"]["66124402"])==1
    assert r["nonempty_by_column"]["NEIGETOT"]==1
    print("French nivo archive selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-mf-nivo"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
