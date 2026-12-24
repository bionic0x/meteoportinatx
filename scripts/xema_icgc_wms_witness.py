"""Bounded public ICGC point witness. WMS samples are not surveyed sensor heights."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET

from arome_xema_native_m2 import STATIONS

BASE="https://geoserveis.icgc.cat/servei/catalunya/elevacions-territorial/wms"
LAYERS={"bt5m":"model-elevacions-terreny-catalunya-topografic-5m-2009-2018",
        "lidar2m":"model-elevacions-terreny-catalunya-lidar-2m-2008-2011",
        "lidar50cm":"model-elevacions-terreny-catalunya-lidar-50cm-2021-2023"}
NS={"w":"http://www.opengis.net/wms"}
MAX_BYTES=4*1024*1024
HALF_DEG=0.00005

def point_params(lat,lon,layer,fmt):
    # WMS 1.3.0 EPSG:4326 uses latitude,longitude axis order.
    return {"SERVICE":"WMS","VERSION":"1.3.0","REQUEST":"GetFeatureInfo",
            "CRS":"EPSG:4326","BBOX":",".join(f"{v:.8f}" for v in (lat-HALF_DEG,lon-HALF_DEG,lat+HALF_DEG,lon+HALF_DEG)),
            "WIDTH":21,"HEIGHT":21,"I":10,"J":10,"LAYERS":layer,"QUERY_LAYERS":layer,
            "STYLES":"","FORMAT":"image/png","INFO_FORMAT":fmt,"FEATURE_COUNT":1}

def fetch(params):
    url=BASE+"?"+urlencode(params)
    req=Request(url,headers={"User-Agent":"MeteoPortinatx bounded geodetic witness/1"})
    with urlopen(req,timeout=45) as res:
        final=res.geturl()
        if urlsplit(final).scheme!="https" or urlsplit(final).hostname!=urlsplit(BASE).hostname:
            raise ValueError("unexpected provider redirect")
        raw=res.read(MAX_BYTES+1)
        if not raw or len(raw)>MAX_BYTES:raise ValueError("response size")
        meta={"url":url,"resolved_url":final,"status":res.status,"content_type":res.headers.get("Content-Type"),
              "bytes":len(raw),"sha256":sha256(raw).hexdigest(),
              "retrieved_utc":datetime.now(timezone.utc).isoformat()}
    return raw,meta

def capabilities(raw):
    root=ET.fromstring(raw)
    if root.tag!="{http://www.opengis.net/wms}WMS_Capabilities" or root.get("version")!="1.3.0":
        raise ValueError("unexpected capabilities schema")
    formats=[e.text for e in root.findall(".//w:Request/w:GetFeatureInfo/w:Format",NS)]
    choices=[f for f in ("application/json","application/geo+json","text/plain","application/vnd.ogc.gml","text/xml","text/html") if f in formats]
    layers={}
    def walk(node,queryable=False,crs=()):
        q=node.get("queryable",str(int(queryable)))=="1"
        own=tuple(c.text for c in node.findall("w:CRS",NS))
        name=node.findtext("w:Name",namespaces=NS)
        if name:layers[name]={"queryable":q,"epsg4326":"EPSG:4326" in crs+own}
        for child in node.findall("w:Layer",NS):walk(child,q,crs+own)
    for layer in root.findall("./w:Capability/w:Layer",NS):walk(layer)
    return choices,layers,formats

def replay(out):
    out.mkdir(parents=True,exist_ok=False)
    raw,meta=fetch({"SERVICE":"WMS","VERSION":"1.3.0","REQUEST":"GetCapabilities"})
    (out/"capabilities.xml").write_bytes(raw)
    choices,layers,formats=capabilities(raw)
    rows=[]
    for sid,st in sorted(STATIONS.items()):
        for key,layer in LAYERS.items():
            row={"station":sid,"lat":st["lat"],"lon":st["lon"],"declared_elevation_m":st["elevation_m"],
                 "layer":layer,"product":key,"state":"UNKNOWN","elevation_m":None}
            if not choices or not all(layers.get(layer,{}).get(k) is True for k in ("queryable","epsg4326")):
                rows.append({**row,"reason":"UNADVERTISED_QUERY_SUPPORT"});continue
            try:
                raw,info=fetch(point_params(st["lat"],st["lon"],layer,choices[0]))
                name=f"{sid}-{key}.raw"
                (out/name).write_bytes(raw)
                row.update({"state":"RAW_CAPTURED","filename":name,"response":info,"format":choices[0]})
            except (HTTPError,URLError,TimeoutError,ValueError) as exc:
                row.update({"reason":type(exc).__name__,"detail":str(exc)[:300]})
            rows.append(row)
    report={"schema":"xema-icgc-wms-witness/1","capabilities":meta,"formats":formats,"rows":rows,
            "requested":12,"captured":sum(r["state"]=="RAW_CAPTURED" for r in rows),
            "numeric_values_verified":0,"sensor_height_verified":False,"calibrated":False,
            "note":"Preserve raw GetFeatureInfo before decoding. A successful response may be an OGC exception, color value or NoData; do not infer elevation. Terrain is not sensor or AROME model height."}
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({"captured":report["captured"],"formats":formats,"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);replay(p.parse_args().out)
