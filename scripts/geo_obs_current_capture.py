#!/usr/bin/env python3
"""One bounded current-source capture; separate from deterministic frozen replay."""
import argparse
import bz2
from datetime import datetime,timezone
import json
import math
from pathlib import Path
from urllib.request import Request,urlopen
from geo_obs_spatial_operator import canonical,sha
from regional_grid_snow_observations import main as snow_capture

CYCLE="2026121912"
LEADS=(21,24)
FIELDS={"aswdir_s":198,"aswdifd_s":199}
POINTS=((42.25,2.),(42.5,1.5),(42.5,1.75))

def fetch(url,cap):
    with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx-research/0.8"}),timeout=30) as resp:
        if not resp.geturl().startswith("https://opendata.dwd.de/"):raise ValueError("unexpected host")
        raw=resp.read(cap+1)
    if len(raw)>cap:raise ValueError("response cap")
    return raw

def icon(out):
    import eccodes as ec
    rows=[]
    for field,param in FIELDS.items():
        for h in LEADS:
            name=f"icon-eu_europe_regular-lat-lon_single-level_{CYCLE}_{h:03d}_{field.upper()}.grib2.bz2"
            url=f"https://opendata.dwd.de/weather/nwp/icon-eu/grib/12/{field}/{name}"
            row={"field":field,"lead_h":h,"url":url,"status":"UNKNOWN"}
            try:
                raw=fetch(url,5_000_000);(out/name).write_bytes(raw)
                row.update(file=name,bytes=len(raw),sha256=sha(raw))
                dec=bz2.BZ2Decompressor();message=dec.decompress(raw,max_length=20_000_001)
                if len(message)>20_000_000 or not dec.eof or dec.unused_data or message[:4]!=b"GRIB" or message[-4:]!=b"7777":raise ValueError("GRIB framing")
                gid=ec.codes_new_from_message(message)
                try:
                    keys=("centre","dataDate","dataTime","discipline","parameterCategory","parameterNumber","typeOfLevel","stepType","startStep","endStep","stepUnits","units","gridType")
                    meta={k:ec.codes_get(gid,k) for k in keys};row["metadata"]=meta
                    if meta["centre"]!="edzw" or (meta["dataDate"],meta["dataTime"])!=(20261219,1200) or (meta["discipline"],meta["parameterCategory"],meta["parameterNumber"])!=(0,4,param) or meta["typeOfLevel"]!="surface" or meta["stepType"]!="avg" or meta["startStep"]!=0 or meta["endStep"]!=h or meta["stepUnits"]!=1 or meta["units"].replace(" ","") not in ("Wm**-2","Wm-2","W/m^2","W/m2"):
                        raise ValueError("metadata differs")
                    samples=[]
                    for lat,lon in POINTS:
                        p=ec.codes_grib_find_nearest(gid,lat,lon)[0]
                        v=float(p["value"])
                        if not math.isfinite(v) or not 0<=v<=1600 or p["distance"]>15:raise ValueError("invalid grid sample")
                        samples.append({"target":[lat,lon],"node":[float(p["lat"]),float(p["lon"])],"value":v})
                    row.update(status="DECODED",samples=samples,message_sha256=sha(message))
                finally:ec.codes_release(gid)
            except Exception as exc:row.update(error_type=type(exc).__name__,http_status=getattr(exc,"code",None))
            rows.append(row)
    intervals=[]
    for f in FIELDS:
        a,b=[x for x in rows if x["field"]==f]
        if any(x["status"]!="DECODED" for x in (a,b)):continue
        for x,y in zip(a["samples"],b["samples"]):
            if x["node"]!=y["node"] or x["target"]!=y["target"]:raise ValueError("node mismatch")
            v=(24*y["value"]-21*x["value"])/3
            intervals.append({"field":f,"node":x["node"],"target":x["target"],
                              "mean_w_m2":v if 0<=v<=1600 else None,"raw_difference_w_m2":v,
                              "source_sha256":[a["sha256"],b["sha256"]]})
    return {"cycle":CYCLE,"rows":rows,"interval_21_24":intervals,"provider_regular_grid":True,"forecast_not_observation":True}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(exist_ok=False);start=datetime.now(timezone.utc).isoformat()
    snow_capture(a.out/"xema")
    d={"schema":"geo-obs-current-source-capture/0.1","started_utc":start,"finished_utc":None,
       "icon":icon(a.out),"xema_manifest_sha256":sha((a.out/"xema/manifest.json").read_bytes()),
       "operational":False,"ledger_eligible":False,"physical_validation":False}
    d["finished_utc"]=datetime.now(timezone.utc).isoformat();d["sha256_receipt"]=sha(canonical(d))
    (a.out/"receipt.json").write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("ICON",[(x["field"],x["lead_h"],x["status"],x.get("http_status"),x.get("error_type")) for x in d["icon"]["rows"]],d["icon"]["interval_21_24"])
if __name__=="__main__":main()
