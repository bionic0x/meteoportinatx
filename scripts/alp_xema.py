#!/usr/bin/env python3
"""RC3: preserve public XEMA measured rows and QC; no fabricated station pairing."""
import argparse
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime,timedelta,timezone
from pathlib import Path

BASE="https://analisi.transparenciacatalunya.cat/resource/"
STATIONS={"DP":{"name":"Das - Aeròdrom","lat":42.38603,"lon":1.86639,"elevation_m":1096},
          "Z3":{"name":"Malniu","lat":42.46605,"lon":1.77850,"elevation_m":2229},
          "Z9":{"name":"Cadí Nord - Prat d'Aguiló","lat":42.29265,"lon":1.71498,"elevation_m":2145}}
LIMIT=5000


_attempts = ContextVar("alp_xema_attempts", default=None)


@contextmanager
def observe_attempts():
    """Private local count, separate from the Open-Meteo quota."""
    stats = {"scope":"XEMA urlopen calls only","hours_utc":{},"global_budget_verified":False}
    token = _attempts.set(stats)
    try:
        yield stats
    finally:
        _attempts.reset(token)


def fetch(dataset,params):
    url=BASE+dataset+".json?"+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-ALP/RC3 research","Accept":"application/json"})
    stats = _attempts.get()
    if stats is not None:
        hour = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H")
        buckets = stats["hours_utc"]
        buckets[hour] = buckets.get(hour,0)+1
    with urllib.request.urlopen(req,timeout=60) as res:
        if urllib.parse.urlsplit(res.geturl()).hostname!="analisi.transparenciacatalunya.cat":
            raise ValueError("unexpected source host")
        raw=res.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:
        raise ValueError("oversized XEMA response")
    return raw,url


def normalize(raw):
    rows=json.loads(raw)
    if not isinstance(rows,list) or len(rows)>=LIMIT:
        raise ValueError("XEMA response truncated or invalid")
    seen=set()
    out=[]
    for row in rows:
        station=row["codi_estacio"]
        if station not in STATIONS:
            raise ValueError("unexpected station")
        stamp=row["data_lectura"]
        datetime.fromisoformat(stamp.replace("Z","+00:00"))
        code=str(row["codi_variable"])
        state=row.get("codi_estat")
        key=(station,code,stamp)
        if key in seen:
            raise ValueError("duplicate observation")
        seen.add(key)
        raw_value=row.get("valor_lectura")
        try:
            v=None if isinstance(raw_value,bool) else float(raw_value)
        except (ValueError,TypeError):
            v=None
        if v is not None and not math.isfinite(v):
            v=None
        out.append({"station_id":station,"variable_code":code,"source_timestamp":stamp,
                    "raw_numeric_value":v,"value":v if state in ("T","V") else None,"qc":state,
                    "validated":state=="V" and v is not None,
                    "interval_metadata":row.get("codi_base"),"extreme_timestamp":row.get("data_extrem")})
    return out


def capture(out):
    now=datetime.now(timezone.utc)
    lower=(now-timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%S")
    raw,url=fetch("nzvn-apee",{"$where":"codi_estacio in ('DP','Z3','Z9') AND data_lectura >= '"+lower+"'",
                             "$order":"data_lectura DESC,codi_estacio,codi_variable","$limit":str(LIMIT)})
    out.mkdir(parents=True,exist_ok=False)
    (out/"measurements.json").write_bytes(raw)
    meta,mu=fetch("4fb2-n3yi",{"$limit":"1000"})
    (out/"variables.json").write_bytes(meta)
    rows=normalize(raw)
    report={"schema":"alp-xema-capture/1","retrieved_at":now.isoformat(),
            "source":url,"metadata_source":mu,"stations":STATIONS,
            "source_sha256":{"measurements":hashlib.sha256(raw).hexdigest(),"variables":hashlib.sha256(meta).hexdigest()},
            "rows":rows,"counts":{k:{"rows":sum(r["station_id"]==k for r in rows),
            "validated":sum(r["station_id"]==k and r["validated"] for r in rows)} for k in STATIONS},
            "semantic":"observed source rows; original timestamp and variable code; no automatic pairing",
            "matching_state":"NOT_EXECUTED", "matched_forecast_pairs":0}
    (out/"observations.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"counts":report["counts"],"matching_state":report["matching_state"],"matched_forecast_pairs":0}))
    return bool(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    return 0 if capture(a.out) else 1


if __name__=="__main__":
    raise SystemExit(main())
