#!/usr/bin/env python3
"""Preserve two exact IFS native lead times before rolling archive expiry."""
import argparse
import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT="https://data.ecmwf.int/forecasts/20261218/06z/ifs/0p25/oper/"
STEPS=(9,12)
PARAMS=("strd","ssrd","skt","asn","sd","rsn")
MAX_FIELD=8*1024*1024
MAX_TOTAL=32*1024*1024


def digest(b):
    return hashlib.sha256(b).hexdigest()


def select(index,step,param):
    rows=[json.loads(line) for line in index.decode("utf-8").splitlines() if line.strip()]
    candidates=[r for r in rows if r.get("param")==param and r.get("levtype")=="sfc"
                and str(r.get("date"))=="20261218" and str(r.get("time")).zfill(4)=="0600"
                and str(r.get("step")).split("-")[-1]==str(step)
                and r.get("stream")=="oper" and r.get("type")=="fc"]
    if not candidates:
        return None
    if len(candidates)!=1:
        raise ValueError("Ambiguous native field")
    r=candidates[0]
    offset,length=r["_offset"],r["_length"]
    if type(offset)!=int or type(length)!=int or offset<0 or not 20<=length<=MAX_FIELD:
        raise ValueError("Invalid byte range")
    return r


def validate_range(status,header,raw,offset,length):
    match=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",header or "")
    if status!=206 or not match or (int(match[1]),int(match[2]))!=(offset,offset+length-1) or int(match[3])<=offset+length-1:
        raise ValueError("HTTP byte range mismatch")
    if len(raw)!=length or raw[:4]!=b"GRIB" or raw[7]!=2 or raw[-4:]!=b"7777":
        raise ValueError("Invalid GRIB2 framing")
    if int.from_bytes(raw[8:16],"big")!=length:
        raise ValueError("GRIB2 message length mismatch")


def read_index(url):
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO05-research/0.1"})
    with urllib.request.urlopen(req,timeout=30) as resp:
        raw=resp.read(2*1024*1024+1)
    if not raw or len(raw)>2*1024*1024:
        raise ValueError("Invalid index size")
    return raw


def read_field(url,offset,length):
    end=offset+length-1
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO05-research/0.1",
                                           "Range":f"bytes={offset}-{end}","Accept-Encoding":"identity"})
    with urllib.request.urlopen(req,timeout=30) as resp:
        if resp.status!=206:
            raise ValueError("Range not honored; full body not downloaded")
        header=resp.headers.get("Content-Range")
        raw=resp.read(length+1)
        validate_range(resp.status,header,raw,offset,length)
    return raw,header


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"kind":"NATIVE_IFS_FIELD_ARCHIVE_PILOT","operational":False,
             "cycle_utc":"2026-12-18T06:00:00Z","resolution_deg":.25,"steps_h":STEPS,
             "product":"ifs/0p25/oper/fc","fields":{},"decoded":False,
             "interval_flux_w_m2":None,
             "notice":"Index identity and GRIB2 framing checked only; decode keys and accumulation periods before use.",
             "source_docs":"https://confluence.ecmwf.int/spaces/DAC/pages/738041083/ECMWF+open+data+getting+the+data"}
    stop=False
    total=0
    for step in STEPS:
        prefix=ROOT+f"20261218060000-{step}h-oper-fc"
        item={"index_url":prefix+".index","fields":{}}
        receipt["fields"][str(step)]=item
        if stop:
            item["status"]="NOT_REQUESTED_AFTER_RATE_LIMIT"
            continue
        try:
            index=read_index(item["index_url"])
            (out/f"step{step}.index").write_bytes(index)
            item["index_sha256"]=digest(index)
        except (OSError,ValueError) as exc:
            code=getattr(exc,"code",None)
            item.update(status="UNKNOWN",error_type=type(exc).__name__,http_status=code)
            stop=code==429
            continue
        for param in PARAMS:
            result={"status":"UNKNOWN"}
            item["fields"][param]=result
            if stop:
                result["status"]="NOT_REQUESTED_AFTER_RATE_LIMIT"
                continue
            try:
                r=select(index,step,param)
                if r is None:
                    result["status"]="NOT_IN_INDEX"
                    continue
                length=r["_length"]
                result["index_record"]=r
                if total+length>MAX_TOTAL:
                    result["status"]="BYTE_BUDGET_EXCEEDED"
                    continue
                raw,header=read_field(prefix+".grib2",r["_offset"],length)
                name=f"step{step}-{param}.grib2"
                (out/name).write_bytes(raw)
                total+=len(raw)
                result.update(status="RAW_FRAMING_VERIFIED",file=name,sha256=digest(raw),
                              bytes=len(raw),content_range=header)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                code=getattr(exc,"code",None)
                result.update(error_type=type(exc).__name__,http_status=code)
                stop=code==429
    receipt["total_grib_bytes"]=total
    receipt["acquired_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"total_grib_bytes":total,"steps":{k:{"status":v.get("status"),"fields":{p:r["status"] for p,r in v["fields"].items()}} for k,v in receipt["fields"].items()}}))
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    run(p.parse_args().out_dir)


if __name__=="__main__":
    main()
