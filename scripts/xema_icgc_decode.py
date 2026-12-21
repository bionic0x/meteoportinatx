"""Strict replay of immutable ICGC point witnesses, not sensor survey."""
import argparse
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
import zipfile

from xema_icgc_wms_witness import BASE, LAYERS, STATIONS, point_params
from arome_xema_multicell import distance
from alp_radiation_preserve import download_original

ARTIFACT=17442951659
ZIP_SHA="33cde0c7bb0925f393a6a8a8bb2194feb0a565039303efadda28b8cfd11838ac"
RECEIPT_SHA="984a0576c56df04f54a136dc1ac39d39ea35f06603ae95d281cbbad1c7d6e409"
CRS="urn:ogc:def:crs:OGC:1.3:CRS84"

def checked(z,name,meta):
    b=z.read(name)
    if len(b)!=meta["bytes"] or sha256(b).hexdigest()!=meta["sha256"]:raise ValueError("member identity")
    return b

def number(v):
    if isinstance(v,bool) or not isinstance(v,(str,float,int)):raise ValueError("non numeric value")
    v=float(v)
    if not math.isfinite(v):raise ValueError("nonfinite")
    return v

def point(raw,layer,lat,lon,max_distance=5):
    d=json.loads(raw)
    if d.get("type")!="FeatureCollection" or d.get("name")!=layer or d.get("crs",{}).get("properties",{}).get("name")!=CRS:
        raise ValueError("layer or CRS mismatch")
    features=d.get("features",[])
    if len(features)!=1:raise ValueError("point count")
    f=features[0];g=f["geometry"];p=f["properties"]
    if f.get("type")!="Feature" or g.get("type")!="Point" or len(g["coordinates"])!=2:
        raise ValueError("geometry")
    x,y=map(number,g["coordinates"])
    if not -180<=x<=180 or not -90<=y<=90:raise ValueError("coordinates")
    if abs(number(p["x"])-x)>1e-6 or abs(number(p["y"])-y)>1e-6:raise ValueError("attribute coordinates")
    dist=distance((lat,lon),(y,x))
    if dist>max_distance:raise ValueError("coordinate displacement")
    h=number(p["Elevació"])
    if not -100<h<3500:raise ValueError("height QC")
    return {"elevation_m":h,"sample_lon":x,"sample_lat":y,"distance_m":dist}

def replay(raw):
    if len(raw)!=11501 or sha256(raw).hexdigest()!=ZIP_SHA:raise ValueError("original ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.namelist())!=14 or len(set(z.namelist()))!=14 or z.testzip() is not None:raise ValueError("ZIP roster/CRC")
        rec=z.read("receipt.json")
        if sha256(rec).hexdigest()!=RECEIPT_SHA:raise ValueError("receipt identity")
        d=json.loads(rec)
        if d["schema"]!="xema-icgc-wms-witness/1" or d["captured"]!=12 or d["numeric_values_verified"]!=0 or len(d["rows"])!=12:raise ValueError("receipt contract")
        checked(z,"capabilities.xml",d["capabilities"])
        rows=[];seen=set()
        for r in d["rows"]:
            sid,key=r["station"],r["product"];st=STATIONS[sid];layer=LAYERS[key]
            if (sid,key) in seen:raise ValueError("duplicate")
            seen.add((sid,key))
            if (r["lat"],r["lon"],r["declared_elevation_m"],r["layer"],r["filename"],r["state"],r["format"])!=(st["lat"],st["lon"],st["elevation_m"],layer,f"{sid}-{key}.raw","RAW_CAPTURED","application/json"):
                raise ValueError("roster")
            meta=r["response"];url=urlsplit(meta["url"]);base=urlsplit(BASE)
            expected=point_params(st["lat"],st["lon"],layer,"application/json")
            if (url.scheme,url.netloc,url.path)!=(base.scheme,base.netloc,base.path) or parse_qs(url.query,keep_blank_values=True)!={k:[str(v)] for k,v in expected.items()} or meta["status"]!=200:
                raise ValueError("request identity")
            v=point(checked(z,r["filename"],meta),layer,st["lat"],st["lon"])
            rows.append({"station":sid,"product":key,"declared_elevation_m":st["elevation_m"],"source_sha256":meta["sha256"],**v,"delta_m":v["elevation_m"]-st["elevation_m"]})
        if seen!={(s,k) for s in STATIONS for k in LAYERS}:raise ValueError("incomplete roster")
    return {"schema":"xema-icgc-decoded/1","original_artifact":ARTIFACT,"original_zip_sha256":ZIP_SHA,"original_receipt_sha256":RECEIPT_SHA,"rows":rows,"numeric_values_verified":len(rows),"max_abs_delta_m":max(abs(r["delta_m"]) for r in rows),"max_sample_distance_m":max(r["distance_m"] for r in rows),"sensor_height_verified":False,"official_station_datum_verified":False,"calibrated":False,"note":"Independent terrain corroboration, not survey accuracy, forecast adjustment or datum equivalence."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--zip",type=Path)
    a=p.parse_args();d=replay(a.zip.read_bytes() if a.zip else download_original(ARTIFACT))
    a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({k:d[k] for k in ("numeric_values_verified","max_abs_delta_m","max_sample_distance_m")}|{"receipt_sha256":sha256(raw.encode()).hexdigest()}))
