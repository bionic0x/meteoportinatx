#!/usr/bin/env python3
"""Prospective station snow-depth evidence, not piste initialization."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import math
import alp_xema as xema

STATIONS=("DP","Z3","Z9","DG","ZC","ZB")
ROOT=Path(__file__).resolve().parents[1]
UTC=timezone.utc

def numeric(v):
    try:
        x=float(v)
        return x if math.isfinite(x) and 0<=x<=2000 else None
    except (ValueError,TypeError):return None

def digest(b):return hashlib.sha256(b).hexdigest()

def summarize(rows,metadata,retrieved):
    if not isinstance(rows,list) or len(rows)>=xema.LIMIT:raise ValueError("truncated or invalid measurements")
    meta=[r for r in metadata if str(r.get("codi_variable"))=="38"]
    seen=Counter((r.get("codi_estacio"),r.get("data_lectura"),str(r.get("codi_variable"))) for r in rows)
    # Units must be established from explicit variable metadata, not inferred from magnitude.
    units={str(v).strip().lower() for r in meta for k,v in r.items() if "unitat" in k.lower() and v is not None}
    unit_ok=len(meta)==1 and bool(units & {"cm","centímetres","centimetres","centímetre","centimetre"}) and not bool(units & {"mm","m"})
    out={}
    for sid in STATIONS:
        records=[];bad=Counter()
        for r in rows:
            if r.get("codi_estacio")!=sid:continue
            if str(r.get("codi_variable"))!="38":raise ValueError("unexpected variable")
            t=r.get("data_lectura");key=(sid,t,"38")
            if seen[key]!=1:bad["DUPLICATE"]+=1;continue
            try:d=datetime.fromisoformat(t.replace("Z","+00:00"))
            except (ValueError,TypeError,AttributeError):bad["BAD_TIMESTAMP"]+=1;continue
            v=numeric(r.get("valor_lectura"))
            state=r.get("codi_estat")
            # Naive source timestamps are retained verbatim; no UTC assertion.
            aware=d.utcoffset() is not None
            if aware and d>retrieved:bad["FUTURE"]+=1;continue
            if v is None:bad["INVALID_VALUE"]+=1
            if state!="V":bad["NOT_VALIDATED"]+=1
            records.append({"source_timestamp":t,"timestamp_explicit_offset":aware,
                "source_qc":state,"raw_value":v,"depth_cm":v if unit_ok and state=="V" else None,
                "interval_metadata":r.get("codi_base"),"extreme_timestamp":r.get("data_extrem")})
        records.sort(key=lambda r:r["source_timestamp"])
        valid=[r for r in records if r["depth_cm"] is not None]
        out[sid]={"rows":len(records),"qc_counts":dict(Counter(r["source_qc"] or "missing" for r in records)),
            "rejections":dict(bad),"validated_depth_count":len(valid),
            "latest_validated_depth":valid[-1] if valid else None,
            "latest_reported":records[-1] if records else None,"records":records,
            "initialization_state":"UNKNOWN","initialization_reason":"station depth only; no direct piste density/liquid or co-located full state"}
    return {"variable_metadata":meta,"unit_state":"VERIFIED_CM" if unit_ok else "UNKNOWN","stations":out}

def inventory():
    p=ROOT/"docs/datos/sepi-ops/estaciones_nieve.csv";raw=p.read_bytes()
    rows=list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    swe=[r for r in rows if r["variable"]=="CHARGENEIGE"]
    return {"source_sha256":digest(raw),"rows":len(rows),"mf_swe_series":len(swe),
        "mf_swe_nonempty_series":sum(int(r["dias_con_dato"])>0 for r in swe),
        "note":"Archived inventory availability only, not current observation or QC; XEMA count column may count records rather than days."}

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    begun=datetime.now(UTC)
    lower=(begun-timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
    query={"$where":"codi_estacio in ("+",".join("'"+s+"'" for s in STATIONS)+") AND codi_variable='38' AND data_lectura >= '"+lower+"'",
           "$order":"data_lectura DESC,codi_estacio","$limit":str(xema.LIMIT)}
    report={"schema":"regional-snow-observations/1","started_utc":begun.isoformat(),
        "inventory":inventory(),"actual_initial_pack":None,"calibrated":False,"state":"UNKNOWN"}
    try:
        raw,url=xema.fetch("nzvn-apee",query)
        (out/"measurements.json").write_bytes(raw)
        report.update(measurements_url=url,measurements_sha256=digest(raw))
        meta,mu=xema.fetch("4fb2-n3yi",{"$limit":"1000"})
        (out/"variables.json").write_bytes(meta)
        report.update(metadata_url=mu,metadata_sha256=digest(meta))
        retrieved=datetime.now(UTC)
        report.update(retrieved_utc=retrieved.isoformat(),**summarize(json.loads(raw),json.loads(meta),retrieved))
        report["state"]="CAPTURED" if any(r["rows"] for r in report["stations"].values()) else "NO_ROWS"
    except Exception as e:report["error"]=str(e)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={**report}
    if "stations" in compact:
        compact["stations"]={k:{a:b for a,b in r.items() if a!="records"} for k,r in compact["stations"].items()}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))
    return report["state"]=="CAPTURED"

def selftest():
    t=datetime(2026,12,19,12,tzinfo=UTC)
    row={"codi_estacio":"Z3","codi_variable":"38","data_lectura":"2026-12-19T10:00:00","valor_lectura":"42","codi_estat":"V"}
    r=summarize([row],[{"codi_variable":"38","unitat":"cm"}],t)
    assert r["stations"]["Z3"]["latest_validated_depth"]["depth_cm"]==42
    assert r["stations"]["Z3"]["initialization_state"]=="UNKNOWN"
    assert summarize([row,row],[{"codi_variable":"38","unitat":"cm"}],t)["stations"]["Z3"]["rows"]==0
    assert summarize([row],[],t)["stations"]["Z3"]["validated_depth_count"]==0
    assert summarize([{**row,"codi_estat":"T"}],[{"codi_variable":"38","unitat":"cm"}],t)["stations"]["Z3"]["validated_depth_count"]==0
    print("snow observation evidence selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-snow-observations"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
