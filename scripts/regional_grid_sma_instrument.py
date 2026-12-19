#!/usr/bin/env python3
"""Archive original-language instrument metadata; never infer snowfall method or QC."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import regional_grid_sma as sma

STATIONS={"99130022":("Coll Ordino",1901),"99130012":("Bony de les Neres",2080)}
BASE="https://www.meteo.ad/estacions/"
FIELDS=("Nom","Codi","Coordenades","Altitud","Orientació","Tipus i model de l'estació",
        "Variables mesurades","Periode de mesura","Freqüència de mesura")

def parse(raw,sid):
    fields={}
    for table in sma.tables(raw):
        for row in table:
            if len(row)!=2:continue
            k=row[0].strip().rstrip(":")
            if k not in FIELDS:continue
            if k in fields and fields[k]!=row[1]:raise ValueError("conflicting field")
            fields[k]=row[1]
    name,z=STATIONS[sid]
    if fields.get("Nom")!=name or fields.get("Codi")!=sid or fields.get("Altitud")!=f"{z} m":
        raise ValueError("station identity mismatch")
    v=fields.get("Variables mesurades","")
    return {"station_id":sid,"source_fields":fields,"snow_depth_documented":"gruix de neu" in v.casefold(),
            "instrument_model_documented":bool(fields.get("Tipus i model de l'estació")),
            "measurement_frequency_documented":bool(fields.get("Freqüència de mesura")),
            "fresh_snow_measurement_method":None,"documented_observation_qc":None,
            "eligible_for_scoring":False}

def capture(out):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"regional-sma-instrument-evidence/1","stations":{},"admitted":0,"calibrated":False}
    for sid in STATIONS:
        r={"state":"UNKNOWN","requested_at":dt.datetime.now(dt.timezone.utc).isoformat()}
        report["stations"][sid]=r
        try:
            raw,url=sma.fetch(BASE+sid)
            p=out/(sid+".html");p.write_bytes(raw)
            r.update(source_url=url,file=p.name,sha256=hashlib.sha256(raw).hexdigest(),
                     retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
            r.update(parse(raw,sid),state="OFFICIAL_METADATA_CAPTURED")
        except Exception as exc:r["error"]=str(exc)
    report["complete_metadata"]=sum(r["state"]=="OFFICIAL_METADATA_CAPTURED" and r["snow_depth_documented"] and r["instrument_model_documented"] and r["measurement_frequency_documented"] for r in report["stations"].values())
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
    return report["complete_metadata"]==len(STATIONS)

def selftest():
    fields={"Nom":"Coll Ordino","Codi":"99130022","Altitud":"1901 m","Tipus i model de l'estació":"Automàtica Campbell","Variables mesurades":"Temperatura, gruix de neu","Freqüència de mesura":"Minutal i horaria"}
    raw=("<table>"+"".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k,v in fields.items())+"</table>").encode()
    r=parse(raw,"99130022")
    assert r["snow_depth_documented"] and r["instrument_model_documented"] and r["measurement_frequency_documented"]
    assert r["fresh_snow_measurement_method"] is None and not r["eligible_for_scoring"]
    try:parse(raw,"99130012")
    except ValueError:pass
    else:raise AssertionError("incorrect station admitted")
    print("SMA instrument metadata selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-sma-instrument"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if capture(a.out) else 2)
