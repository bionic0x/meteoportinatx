"""Opt-in native AROME acquisition: fresh catalogue, bounded pilot, immutable raw.
Run only from an authorized environment. Never invoked by PR CI.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

from geo05_native_profile_request_plan import BASE, load, plan

WCS="{http://www.opengis.net/wcs/2.0}"
GML="{http://www.opengis.net/gml/3.2}"
RG="{http://www.opengis.net/gml/3.3/rgrid}"
PARAM={"t":(0,0,"K"),"tw":(0,27,"K"),"rh":(1,1,"%"),"p":(3,0,"Pa"),"terrain":(3,6,"m")}
MAX_XML=8*1024*1024
MAX_GRIB=4*1024*1024

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def now():
    return datetime.now(timezone.utc).isoformat()

def write_new(path,b):
    with path.open("xb") as f:f.write(b)
    return {"file":path.name,"bytes":len(b),"sha256":sha256(b).hexdigest()}

def request(op,params):
    return BASE.rsplit("/",1)[0]+"/"+op+"?"+urlencode(params)

def get(url,key,limit):
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname!="public-api.meteofrance.fr" or not u.path.startswith(urlsplit(BASE).path.rsplit("/",1)[0]+"/") or u.username or u.password or u.fragment:
        raise ValueError("unexpected source")
    req=Request(url,headers={"apikey":key,"Accept":"application/octet-stream","User-Agent":"MeteoPortinatx GEO05 research/1"})
    with build_opener(NoRedirect()).open(req,timeout=60) as res:
        if res.status!=200 or res.geturl()!=url:raise ValueError("unexpected response")
        raw=res.read(limit+1)
    if not raw or len(raw)>limit or key.encode() in raw:raise ValueError("invalid bounded response")
    return raw

def xml(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("unexpected XML declarations")
    return ET.fromstring(raw)

def catalogue_ids(raw):
    root=xml(raw)
    if root.tag!=WCS+"Capabilities":raise ValueError("catalogue type")
    ids=[x.text.strip() for x in root.iter(WCS+"CoverageId") if x.text]
    if not ids or len(ids)!=len(set(ids)):raise ValueError("catalogue identity")
    return set(ids)

def verify_description(raw,cid,heights):
    root=xml(raw)
    if root.tag!=WCS+"CoverageDescriptions":raise ValueError("description type")
    entries=root.findall(WCS+"CoverageDescription")
    if len(entries)!=1 or entries[0].findtext(WCS+"CoverageId")!=cid:raise ValueError("coverage identity")
    d=entries[0];axes={}
    for a in d.iter(RG+"GeneralGridAxis"):
        name=a.findtext(RG+"gridAxesSpanned")
        if not name or name in axes:raise ValueError("duplicate or unknown axis")
        axes[name]=set(map(float,(a.findtext(RG+"coefficients") or "").split()))
    if 0 not in axes.get("time",set()):raise ValueError("lead zero not advertised")
    if heights and not set(heights)<=axes.get("height",set()):raise ValueError("requested heights not advertised")
    if not heights and "height" in axes:raise ValueError("unexpected terrain height axis")
    return {"coverage_id":cid,"heights":sorted(axes.get("height",set())),"lead0":True}

def check_grib(raw,row,cells):
    import eccodes as e
    if len(raw)<20 or raw[:4]!=b"GRIB" or raw[7]!=2 or raw[-4:]!=b"7777" or int.from_bytes(raw[8:16],"big")!=len(raw):raise ValueError("GRIB envelope")
    gid=e.codes_new_from_message(raw)
    try:
        g=lambda k:e.codes_get(gid,k)
        n=lambda k:e.codes_get_long(gid,k)
        t=datetime.fromisoformat(row["cycle"]);h=row["height_agl_m"];cat,num,unit=PARAM[row["field"]]
        expected=(2,"lfpw",0,cat,num,1 if h is None else 103,0 if h is None else h,int(t.strftime("%Y%m%d")),int(t.strftime("%H%M")),0,int(t.strftime("%Y%m%d")),int(t.strftime("%H%M")),"instant","regular_ll",204,unit,0)
        actual=(n("edition"),g("centre"),n("discipline"),n("parameterCategory"),n("parameterNumber"),n("typeOfFirstFixedSurface"),n("level"),n("dataDate"),n("dataTime"),n("endStep"),n("validityDate"),n("validityTime"),g("stepType"),g("gridType"),n("generatingProcessIdentifier"),g("units"),n("bitmapPresent"))
        if actual!=expected:raise ValueError("physical metadata")
        if any(abs(g(k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):raise ValueError("grid spacing")
        coords=[(round(float(y),6),round((float(x)+180)%360-180,6)) for y,x in zip(e.codes_get_array(gid,"latitudes"),e.codes_get_array(gid,"longitudes"))]
        v=[float(x) for x in e.codes_get_values(gid)]
        if len(coords)!=len(v) or len(coords)!=len(set(coords)) or not set(map(tuple,cells))<=set(coords):raise ValueError("exact target cells")
        if not all(math.isfinite(x) for x in v):raise ValueError("nonfinite values")
        return {"cell_count":len(coords),"target_cells":len(cells),"grid_verified":True}
    finally:e.codes_release(gid)

def ordered(p,maximum):
    rows=p["requests"]
    first=[r for r in rows if r["height_agl_m"] in (None,2)]
    rest=[r for r in rows if r["height_agl_m"] not in (None,2)]
    if len(first)!=8 or len(rest)!=96 or maximum not in (8,104):raise ValueError("request roster")
    return (first+rest)[:maximum]

def capture(p,out,key,maximum,getter=get):
    if p["requests_executed"]!=0 or p["operational"] or not key or not key.strip():raise ValueError("capture contract")
    rows=ordered(p,maximum)
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"geo05-native-profile-acquisition/1","started_utc":now(),"max_http_attempts":6+maximum,
            "attempts":0,"metadata":[],"rows":[],"captured":0,"complete":False,
            "datum_verified":False,"operational":False}
    write_new(out/"plan.json",(json.dumps(p,sort_keys=True,allow_nan=False)+"\n").encode())
    def send(url,limit):
        if report["attempts"]>=report["max_http_attempts"]:raise ValueError("budget exhausted")
        if report["attempts"]:time.sleep(1)
        report["attempts"]+=1
        return getter(url,key,limit)
    try:
        cap=request("GetCapabilities",[("service","WCS"),("version","2.0.1"),("language","eng")])
        raw=send(cap,MAX_XML)
        report["metadata"].append({"url":cap,**write_new(out/"capabilities.xml",raw)})
        advertised=catalogue_ids(raw)
        by={}
        for r in p["requests"]:
            cid=parse_qs(urlsplit(r["url"]).query)["coverageid"][0]
            by.setdefault(cid,set())
            if r["height_agl_m"] is not None:by[cid].add(r["height_agl_m"])
        if len(by)!=5 or not set(by)<=advertised:raise ValueError("cycle coverage unavailable")
        for i,(cid,heights) in enumerate(sorted(by.items())):
            url=request("DescribeCoverage",[("service","WCS"),("version","2.0.1"),("coverageID",cid)])
            raw=send(url,MAX_XML)
            entry={"url":url,**write_new(out/f"description-{i}.xml",raw)}
            report["metadata"].append(entry)
            entry.update(verify_description(raw,cid,heights))
        for i,r in enumerate(rows):
            entry={**r,"state":"ATTEMPTED","retrieved_start_utc":now()}
            report["rows"].append(entry)
            raw=send(r["url"],MAX_GRIB)
            entry.update(write_new(out/f"field-{i:03}.grib",raw))
            entry.update(check_grib(raw,r,p["domains"][r["site"]]["cells"]))
            entry.update(state="GRIB_VERIFIED",retrieved_end_utc=now())
            report["captured"]+=1
        report["complete"]=True
    except Exception as exc:
        # Never log exception text, HTTP body or request headers.
        report["stop"]={"type":type(exc).__name__,"http_status":exc.code if isinstance(exc,HTTPError) else None}
    finally:
        report["ended_utc"]=now()
        write_new(out/"receipt.json",(json.dumps(report,sort_keys=True,allow_nan=False,indent=2)+"\n").encode())
    return report["complete"]

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--receipt-zip",type=Path,required=True)
    a.add_argument("--cycle",required=True)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--max-coverages",type=int,choices=(8,104),default=8)
    a.add_argument("--execute",action="store_true")
    x=a.parse_args()
    if not x.execute:raise SystemExit("explicit --execute required; no network performed")
    key=os.environ.get("METEOFRANCE_API_KEY_2")
    if not key:raise SystemExit("authorized METEOFRANCE_API_KEY_2 not available")
    raise SystemExit(0 if capture(plan(load(x.receipt_zip),x.cycle),x.out,key,x.max_coverages) else 1)
