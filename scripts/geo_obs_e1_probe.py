#!/usr/bin/env python3
"""GEO-OBS E1a: exact CLMS OData catalogue inventory, no raster access."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import time
import urllib.parse
import urllib.request
import urllib.error

URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
DATASETS = {
    "FSC": "clms_wsi_fractional-snow-cover_europe_utm_20m_daily_v2",
    "GFSC": "clms_wsi_gap-filled-fractional-snow-cover_europe_utm_60m_daily_v1",
    "SWS": "clms_wsi_sar-wet-snow_europe_utm_60m_daily_v2",
    "WDS": "clms_wsi_wet-dry-snow_europe_utm_60m_daily_v2",
}
AOIS = {"alp2500": [1.84,42.28,2.02,42.38], "grandvalira": [1.58,42.49,1.80,42.61]}
MAX_PAGES = 10
MAX_BYTES = 8 * 1024 * 1024

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def iso(t):
    return t.isoformat(timespec="seconds").replace("+00:00","Z")

def bbox_geojson(path):
    raw = path.read_bytes()
    obj = json.loads(raw)
    points = []
    def walk(v):
        if isinstance(v, dict):
            for k in ("geometry", "geometries", "features", "coordinates"):
                if k in v:
                    walk(v[k])
        elif isinstance(v, list):
            if len(v) >= 2 and all(type(n) in (float,int) for n in v[:2]):
                x,y = v[:2]
                if not (math.isfinite(x) and math.isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90):
                    raise ValueError("Invalid WGS84 coordinate")
                points.append((x,y))
            else:
                for x in v:
                    walk(x)
    walk(obj)
    if not points:
        raise ValueError("Empty geometry")
    x,y = zip(*points)
    bbox = [min(x),min(y),max(x),max(y)]
    if not (0 < bbox[2]-bbox[0] <= 2 and 0 < bbox[3]-bbox[1] <= 2):
        raise ValueError("Discovery envelope must have positive area and span <= 2 degrees")
    return bbox,digest(raw)

def query_url(dataset,bbox,start,end):
    a,b,c,d=bbox
    wkt=f"POLYGON(({a} {b},{c} {b},{c} {d},{a} {d},{a} {b}))"
    filt=("Collection/Name eq 'CLMS' and "
          "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'datasetIdentifier' "
          f"and att/OData.CSC.StringAttribute/Value eq '{dataset}') and "
          f"OData.CSC.Intersects(area=geography'SRID=4326;{wkt}') and "
          f"ContentDate/Start ge {iso(start)} and ContentDate/Start lt {iso(end)}")
    return URL+"?"+urllib.parse.urlencode({"$filter":filt,"$expand":"Attributes",
                                           "$orderby":"ContentDate/Start asc","$top":100})

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise urllib.error.HTTPError(req.full_url,code,"redirect blocked",headers,fp)

def fetch(url,telemetry):
    p=urllib.parse.urlsplit(url)
    if (p.scheme,p.netloc,p.path)!=("https","catalogue.dataspace.copernicus.eu","/odata/v1/Products"):
        raise ValueError("Unexpected pagination endpoint")
    row={"url":url,"status":None,"bytes":None,"sha256_response":None}
    t=time.monotonic()
    try:
        req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"MeteoPortinatx-GEO-OBS/0.1"})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=12) as res:
            row["status"]=res.status
            row["rate_headers"]={k:v for k,v in res.headers.items() if "ratelimit" in k.lower() or "rate-limit" in k.lower()}
            raw=res.read(MAX_BYTES+1)
            row["bytes"]=len(raw)
            if len(raw)>MAX_BYTES:
                raise ValueError("Response exceeds byte cap")
            row["sha256_response"]=digest(raw)
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        row["status"]=e.code
        row["retry_after"]=e.headers.get("Retry-After")
        raise
    finally:
        row["elapsed_ms"]=round((time.monotonic()-t)*1000)
        telemetry.append(row)

def summary(p,product):
    attrs={str(a.get("Name","")).lower():a.get("Value") for a in p.get("Attributes",[]) if isinstance(a,dict)}
    raw= str(attrs.get("orbitdirection","")).upper()
    orbit={"ASCENDING":"ASC","ASC":"ASC","DESCENDING":"DESC","DESC":"DESC"}.get(raw,"UNKNOWN")
    return {"id":p.get("Id"),"name":p.get("Name"),"dataset_identifier":attrs.get("datasetidentifier"),
            "catalogue_content_start":(p.get("ContentDate") or {}).get("Start"),
            "catalogue_content_end":(p.get("ContentDate") or {}).get("End"),
            "publication_utc":p.get("PublicationDate"),
            "orbit_direction":orbit if product in ("SWS","WDS") else "NOT_APPLICABLE",
            "catalogue_cloud_pct":attrs.get("cloudcover"),"sector_cloud_pct":None,
            "acquisition_utc":None,"sha256_source":None,"online":p.get("Online")}

def inventory(url,product,telemetry,get=fetch):
    items={}
    seen=set()
    for _ in range(MAX_PAGES):
        if url in seen:
            raise ValueError("Pagination loop")
        seen.add(url)
        body=get(url,telemetry)
        if not isinstance(body.get("value"),list):
            raise ValueError("Missing OData value list")
        for p in body["value"]:
            s=summary(p,product)
            if not s["id"] or s["dataset_identifier"]!=DATASETS[product]:
                raise ValueError("Product identity or dataset not verified")
            items[s["id"]]=s
        next_url=body.get("@odata.nextLink") or body.get("@OData.nextLink")
        if not next_url:
            return list(items.values()),True
        url=urllib.parse.urljoin(url,next_url)
    return list(items.values()),False

def run(targets,start,end):
    rows=[]
    for site,geo in targets.items():
        for product,dataset in DATASETS.items():
            row={"site":site,"product":product,"dataset":dataset,"geometry":geo,
                 "status":"UNKNOWN","items":[],"telemetry":[]}
            rows.append(row)
            try:
                items,complete=inventory(query_url(dataset,geo["bbox"],start,end),product,row["telemetry"])
                row["items"]=items
                row["status"]=("FOUND" if items else "EMPTY") if complete else "TRUNCATED"
            except (OSError,ValueError,TypeError,KeyError) as e:
                row["status"]="ERROR"
                row["error_type"]=type(e).__name__
                if isinstance(e,urllib.error.HTTPError) and e.code==429:
                    return rows # stop globally on throttling
    return rows

def self_test():
    assert summary({"ContentDate":{"Start":"2026-12-19T06:00:00Z"}},"SWS")["orbit_direction"]=="UNKNOWN"
    assert summary({"Attributes":[{"Name":"orbitDirection","Value":"ASCENDING"}]},"WDS")["orbit_direction"]=="ASC"
    p={"Id":"1","Attributes":[{"Name":"datasetIdentifier","Value":DATASETS["FSC"]}]}
    pages=iter([{"value":[p],"@odata.nextLink":URL+"?page=2"},{"value":[p]}])
    items,ok=inventory(URL,"FSC",[],lambda u,t:next(pages))
    assert ok and len(items)==1
    try:
        inventory(URL,"GFSC",[],lambda u,t:{"value":[p]})
    except ValueError:
        pass
    else:
        raise AssertionError("Wrong dataset accepted")
    print("OData synthetic assertions passed")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end",type=dt.date.fromisoformat)
    parser.add_argument("--days",type=int,default=14,choices=range(1,32))
    parser.add_argument("--aoi",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.out:
        parser.error("--out required")
    if args.aoi:
        bbox,h=bbox_geojson(args.aoi)
        targets={args.aoi.stem:{"bbox":bbox,"geometry_sha256":h,"kind":"GEOJSON_ENVELOPE_ONLY"}}
    else:
        targets={k:{"bbox":v,"geometry_sha256":None,"kind":"PROVISIONAL"} for k,v in AOIS.items()}
    end=dt.datetime.combine(args.end,dt.time.min,dt.timezone.utc) if args.end else dt.datetime.now(dt.timezone.utc)
    start=end-dt.timedelta(days=args.days)
    rows=run(targets,start,end)
    complete=len(rows)==len(targets)*len(DATASETS) and all(r["status"] in ("FOUND","EMPTY") for r in rows)
    found=complete and all(r["status"]=="FOUND" for r in rows)
    receipt={"probe":"GEO-OBS-E1a-ODATA","window_utc":[iso(start),iso(end)],
             "executed_utc":iso(dt.datetime.now(dt.timezone.utc)),
             "catalogue_status":"ALL_DATASETS_FOUND" if found else "COMPLETE_WITH_GAPS" if complete else "INCOMPLETE",
             "e1b":"NOT_TESTED","processing_quota":"UNKNOWN","queries":rows}
    receipt["sha256_receipt"]=digest(canonical(receipt))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(receipt,f,indent=2,allow_nan=False)
        f.write("\n")
    print(receipt["catalogue_status"])
    return 0 if complete else 2

if __name__=="__main__":
    raise SystemExit(main())
