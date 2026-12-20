#!/usr/bin/env python3
"""Read back the immutable first capture and make a distinct bounded catalogue follow-up."""
import argparse
import bz2
from datetime import datetime,timezone
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path
import subprocess
from urllib.request import Request,urlopen
import zipfile
from geo_obs_spatial_operator import canonical,sha
from geo_obs_current_capture import POINTS,FIELDS

ARTIFACT=17333795506
ZIP_SHA="3a7a23a8d86bcff300b17505771a9f10cc73d2e648fe0b9216917bb504636fa9"
CAPTURE_SHA="029ed4061632b2492daec678e350260e96306d5387a6fa2c9ea729ec39541d59"
CYCLE="2026121918"
LEADS=(15,18)
PREFIX="geo-obs-current-capture/"
NAMES=("receipt.json","xema/manifest.json","xema/measurements.json","xema/variables.json")

def restore(path):
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=381659 or sha(raw)!=ZIP_SHA:raise ValueError("first capture ZIP identity")
    path.mkdir(exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("ZIP integrity")
        for name in NAMES:
            dest=path/name;dest.parent.mkdir(exist_ok=True,parents=True);dest.write_bytes(z.read(PREFIX+name))
    cap=json.loads((path/"receipt.json").read_bytes());h=cap.pop("sha256_receipt")
    if h!=CAPTURE_SHA or sha(canonical(cap))!=h:raise ValueError("capture receipt")
    rawm=(path/"xema/manifest.json").read_bytes();m=json.loads(rawm)
    if sha(rawm)!=cap["xema_manifest_sha256"] or any(sha((path/"xema"/name).read_bytes())!=m[key] for name,key in (("measurements.json","measurements_sha256"),("variables.json","metadata_sha256"))):
        raise ValueError("original XEMA identity")
    return {"artifact_id":ARTIFACT,"zip_sha256":ZIP_SHA,"canonical_capture_sha256":CAPTURE_SHA,"bytes_verified":True}

class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.links=set()
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.links.update(v for k,v in attrs if k=="href" and v)

def fetch(url,cap):
    from urllib.parse import urlsplit
    with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx-research/0.8"}),timeout=30) as resp:
        if urlsplit(resp.geturl()).hostname!=urlsplit(url).hostname:raise ValueError("redirect host")
        raw=resp.read(cap+1)
    if len(raw)>cap:raise ValueError("byte limit")
    return raw

def decode(raw,param,h):
    import eccodes as ec
    b=bz2.BZ2Decompressor();message=b.decompress(raw,max_length=20_000_001)
    if len(message)>20_000_000 or not b.eof or b.unused_data or message[:4]!=b"GRIB" or message[-4:]!=b"7777":raise ValueError("GRIB framing")
    gid=ec.codes_new_from_message(message)
    try:
        keys=("centre","dataDate","dataTime","discipline","parameterCategory","parameterNumber","typeOfLevel","stepType","startStep","endStep","stepUnits","units","gridType")
        m={k:ec.codes_get(gid,k) for k in keys}
        if (m["centre"]!="edzw" or (m["dataDate"],m["dataTime"])!=(20261219,1800) or (m["discipline"],m["parameterCategory"],m["parameterNumber"])!=(0,4,param) or m["typeOfLevel"]!="surface" or m["stepType"]!="avg" or m["startStep"]!=0 or m["endStep"]!=h or m["stepUnits"]!=1 or m["units"].replace(" ","") not in ("Wm**-2","Wm-2","W/m^2","W/m2")):
            return {"status":"METADATA_REJECTED","metadata":m,"message_sha256":sha(message)}
        samples=[]
        for lat,lon in POINTS:
            p=ec.codes_grib_find_nearest(gid,lat,lon)[0];v=float(p["value"])
            if not math.isfinite(v) or not 0<=v<=1600 or p["distance"]>15:raise ValueError("invalid native sample")
            samples.append({"target":[lat,lon],"node":[float(p["lat"]),float(p["lon"])],"value":v})
        return {"status":"DECODED","metadata":m,"samples":samples,"message_sha256":sha(message)}
    finally:ec.codes_release(gid)

def followup(out):
    rows=[];catalogues=[]
    for f,param in FIELDS.items():
        url=f"https://opendata.dwd.de/weather/nwp/icon-eu/grib/18/{f}/"
        c={"url":url,"field":f};links=set()
        try:
            raw=fetch(url,1_000_000);name=f+"-catalogue.html";(out/name).write_bytes(raw)
            p=Links();p.feed(raw.decode("utf-8"));links=p.links
            c.update(status="CATALOGUE_CAPTURED",file=name,sha256=sha(raw),matching_cycle_links=sum(CYCLE in v for v in links))
        except Exception as exc:c.update(status="UNKNOWN",error_type=type(exc).__name__,http_status=getattr(exc,"code",None))
        catalogues.append(c)
        for h in LEADS:
            name=f"icon-eu_europe_regular-lat-lon_single-level_{CYCLE}_{h:03d}_{f.upper()}.grib2.bz2"
            row={"field":f,"lead_h":h,"url":url+name,"status":"NOT_IN_CAPTURED_CATALOGUE" if c["status"]=="CATALOGUE_CAPTURED" else "CATALOGUE_UNAVAILABLE"}
            if name in links:
                try:
                    raw=fetch(url+name,5_000_000);(out/name).write_bytes(raw)
                    row.update(file=name,bytes=len(raw),sha256=sha(raw),**decode(raw,param,h))
                except Exception as exc:row.update(status="UNKNOWN",error_type=type(exc).__name__,http_status=getattr(exc,"code",None))
            rows.append(row)
    intervals=[]
    for f in FIELDS:
        a,b=[x for x in rows if x["field"]==f]
        if any(x["status"]!="DECODED" for x in (a,b)):continue
        for x,y in zip(a["samples"],b["samples"]):
            if x["node"]!=y["node"] or x["target"]!=y["target"]:raise ValueError("grid mismatch")
            v=(18*y["value"]-15*x["value"])/3
            intervals.append({"field":f,"node":x["node"],"target":x["target"],"mean_w_m2":v if 0<=v<=1600 else None,"raw_difference_w_m2":v,"source_sha256":[a["sha256"],b["sha256"]]})
    gfs=[]
    for h in LEADS:
        url=f"https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.20261219/18/atmos/gfs.t18z.sfluxgrbf{h:03d}.grib2.idx"
        row={"url":url,"lead_h":h,"status":"UNKNOWN"}
        try:
            raw=fetch(url,1_000_000);name=f"gfs-sflux-{h:03d}.idx";(out/name).write_bytes(raw)
            records=[x for x in raw.decode().splitlines() if any(":"+p+":" in x for p in ("VBDSF","VDDSF","NBDSF","NDDSF","DSWRF"))]
            row.update(status="INDEX_CAPTURED",file=name,sha256=sha(raw),records=records)
        except Exception as exc:row.update(error_type=type(exc).__name__,http_status=getattr(exc,"code",None))
        gfs.append(row)
    return {"icon_cycle":CYCLE,"icon_catalogues":catalogues,"icon_rows":rows,"icon_intervals":intervals,"gfs_sflux_index":gfs,"arome":"DOCUMENTED_GLOBAL_ONLY_PAIR_UNVERIFIED","no_cross_cycle_substitution":True}

def restore_followup(out):
    raw=subprocess.run(["gh","api","repos/bionic0x/meteoportinatx/actions/artifacts/17332489883/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=386651 or sha(raw)!="d4d23060f33fa50c048836e9864a009371628453dc44afe2aa53652a6959bc5b":
        raise ValueError("followup ZIP identity")
    out.mkdir(exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("followup ZIP integrity")
        for name in ("receipt.json","gfs-sflux-015.idx","gfs-sflux-018.idx"):
            (out/name).write_bytes(z.read("geo-obs-radiation-catalogue-followup/"+name))
    d=json.loads((out/"receipt.json").read_bytes());h=d.pop("sha256_receipt")
    if h!="ed7c3c4ee2c7273e6f0509a12d1803adbdd26e13f0e03152a5c3b57d331464ff" or sha(canonical(d))!=h:
        raise ValueError("followup canonical receipt")
    if d["prior_capture"]["canonical_capture_sha256"]!=CAPTURE_SHA or any(d[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
        raise ValueError("followup identity/scope")
    for x in d["gfs_sflux_index"]:
        if x["status"]!="INDEX_CAPTURED" or sha((out/x["file"]).read_bytes())!=x["sha256"]:raise ValueError("GFS index digest")
    print("Frozen first/followup captures verified; no provider call",h)


def main():
    p=argparse.ArgumentParser();p.add_argument("--restore",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--frozen",action="store_true");a=p.parse_args()
    prior=restore(a.restore)
    if a.frozen:
        restore_followup(a.out);return
    a.out.mkdir(exist_ok=False)
    d={"schema":"geo-obs-radiation-catalogue-followup/0.1","started_utc":datetime.now(timezone.utc).isoformat(),"prior_capture":prior,**followup(a.out),"finished_utc":datetime.now(timezone.utc).isoformat(),"operational":False,"physical_validation":False,"ledger_eligible":False}
    d["sha256_receipt"]=sha(canonical(d));(a.out/"receipt.json").write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("ICON catalogue followup",d["icon_catalogues"],[(x["field"],x["lead_h"],x["status"]) for x in d["icon_rows"]],d["icon_intervals"],"GFS",d["gfs_sflux_index"])
if __name__=="__main__":main()
