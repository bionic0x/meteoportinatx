#!/usr/bin/env python3
"""Archive official SMA station sheets and verify bulletin-label candidate identities."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import time
import unicodedata
import regional_grid_sma as sma

STATIONS={
    "Coll Ordino":("99130022",(42.5564,1.5686,1901)),
    "Bony de les Neres":("99130012",(42.5494,1.5717,2080)),
    "Caborreu":("99130024",(42.4349,1.5471,2250)),
    "Sorteny":("99130014",(42.6117,1.5710,2271)),
    "Perafita":("99130010",(42.4689,1.5837,2402)),
    "Tossa Espiolets":("99130019",(42.5587,1.6573,2446)),
    "La Solana":("99130023",(42.5789,1.7509,2470)),
    "Envalira Antenes":("99130027",(42.5330,1.7168,2510)),
    "Les Fonts d'Arinsal":("99130013",(42.5992,1.4773,2681)),
}
BASE="https://www.meteo.ad/en/stations/"
def norm(s):
    return " ".join(unicodedata.normalize("NFC",s).replace("’","'").casefold().split())
def parse(raw,label,sid,expected):
    aliases={"first name":"name","name":"name","nom":"name","nombre":"name",
             "code":"id","codi":"id","código":"id","coordinates":"coordinates","coordenades":"coordinates",
             "coordonnées":"coordinates","coordenadas":"coordinates","altitude":"altitude","altitud":"altitude",
             "hauteur":"altitude","orientation":"orientation","orientació":"orientation",
             "measured variables":"variables","variables mesurades":"variables","variables medidas":"variables",
             "frequency of measurement":"frequency","measurement period":"period"}
    fields={}
    for table in sma.tables(raw):
        for row in table:
            if len(row)!=2:continue
            k=aliases.get(norm(row[0]).rstrip(":"))
            if not k:continue
            if k in fields and fields[k]!=row[1]:raise ValueError("ambiguous sheet field")
            fields[k]=row[1]
    if norm(fields.get("name",""))!=norm(label) or fields.get("id","").strip()!=sid:
        raise ValueError("station identity not established")
    coord=fields.get("coordinates","")
    m=re.search(r"(-?\d+[.,]\d+)\s*[º°]\s*,\s*(-?\d+[.,]\d+)\s*[º°]",coord)
    z=re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*m",fields.get("altitude","").strip())
    if not m or not z:raise ValueError("unrecognized coordinate or altitude")
    lat,lon=map(lambda x:float(x.replace(",",".")),m.groups())
    alt=float(z[1].replace(",","."))
    if not 42.4<=lat<=42.7 or not 1.4<=lon<=1.85 or not 1000<=alt<=3100:
        raise ValueError("station outside expected domain")
    loc=[lat,lon,alt]
    if expected and (abs(lat-expected[0])>0.00015 or abs(lon-expected[1])>0.00015 or abs(alt-expected[2])>1):
        raise ValueError("disagreement with reviewed official coordinates")
    return {"station_id":sid,"label":label,"location":loc,"source_fields":fields,
            "state":"OFFICIAL_SHEET_MATCH_CANDIDATE","coordinate_datum":"NOT_EXPLICITLY_ATTESTED",
            "snow_observation_representativeness":"UNVERIFIED","qc_policy":"UNVERIFIED",
            "eligible_for_scoring":False}
def main(out):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"regional-sma-station-sheets/1","producer":"Servei Meteorològic Nacional d'Andorra",
            "stations":{},"calibrated":False,"admitted_stations":0}
    for label,(sid,expected) in STATIONS.items():
        rec={"station_id":sid,"label":label,"state":"UNKNOWN","reviewed_location":expected,
             "requested_at":dt.datetime.now(dt.timezone.utc).isoformat()}
        report["stations"][label]=rec
        try:
            raw,url=sma.fetch(BASE+sid);name=sid+".html";(out/name).write_bytes(raw)
            rec.update(source_url=url,file=name,source_sha256=hashlib.sha256(raw).hexdigest())
            rec.update(parse(raw,label,sid,expected))
        except Exception as exc:rec["error"]=str(exc)
        rec["retrieved_at"]=dt.datetime.now(dt.timezone.utc).isoformat()
        time.sleep(1)
    report["sheet_matches"]=sum(r["state"]=="OFFICIAL_SHEET_MATCH_CANDIDATE" for r in report["stations"].values())
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
    return report["sheet_matches"]>0
def selftest():
    label="Coll Ordino";sid,expected=STATIONS[label]
    raw=("<table><tr><td>First name</td><td>Coll Ordino</td></tr><tr><td>Code</td><td>99130022</td></tr>"
         "<tr><td>Coordinates</td><td>536935 m, 28819 m / 42.5564 º, 1.5686 º</td></tr>"
         "<tr><td>Altitude</td><td>1901 m</td></tr></table>").encode()
    assert parse(raw,label,sid,expected)["location"]==list(expected)
    assert not parse(raw,label,sid,expected)["eligible_for_scoring"]
    for bad in (raw.replace(b"99130022",b"99130012"),raw.replace(b"1901",b"2200")):
        try:parse(bad,label,sid,expected)
        except ValueError:pass
        else:raise AssertionError("incorrect identity accepted")
    print("SMA station sheet selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-sma-stations"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
