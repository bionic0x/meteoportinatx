#!/usr/bin/env python3
"""Exact byte-range acquisition from frozen GFS sflux indices; no full-file fallback."""
import argparse
import io
import subprocess
import zipfile
import json
import math
from pathlib import Path
import re
import time
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from geo_obs_radiation_catalogue_followup import restore_followup
from geo_obs_spatial_operator import canonical,sha

FIELDS={"DSWRF":(7,192),"VBDSF":(200,),"VDDSF":(201,),"NBDSF":(202,),"NDDSF":(203,)}
POINTS=((42.25,2.),(42.5,1.5),(42.5,1.75))
LEADS=(15,18)
CAP=12_000_000

def ranges(raw,h):
    records=[x.split(":") for x in raw.decode("ascii").splitlines() if x.strip()]
    offsets=sorted(set(int(x[1]) for x in records))
    result={}
    for x in records:
        if len(x)<7 or x[2]!="d=2026121918" or x[3] not in FIELDS or x[4]!="surface" or x[5]!=f"12-{h} hour ave fcst":continue
        lo=int(x[1]);i=offsets.index(lo)
        if i+1==len(offsets) or x[3] in result:raise ValueError("ambiguous or open-ended index")
        hi=offsets[i+1]-1
        if not 16<=hi-lo+1<=CAP:raise ValueError("range cap")
        result[x[3]]=(lo,hi)
    if set(result)!=set(FIELDS):raise ValueError("missing exact index fields")
    return result

def fetch(url,lo,hi):
    with urlopen(Request(url,headers={"Range":f"bytes={lo}-{hi}","Accept-Encoding":"identity","User-Agent":"MeteoPortinatx research"}),timeout=45) as r:
        cr=r.headers.get("Content-Range","")
        match=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",cr)
        if urlsplit(r.geturl()).hostname!=urlsplit(url).hostname or r.status!=206 or not match or tuple(map(int,match.groups()[:2]))!=(lo,hi) or int(match[3])<=hi:
            raise ValueError("range not honored")
        n=hi-lo+1;raw=r.read(n+1)
        if len(raw)!=n:raise ValueError("range length")
        return raw,{"content_range":cr,"etag":r.headers.get("ETag"),"last_modified":r.headers.get("Last-Modified")}

def section3(raw):
    if raw[:4]!=b"GRIB" or raw[7]!=2 or int.from_bytes(raw[8:16],"big")!=len(raw) or raw[-4:]!=b"7777":raise ValueError("GRIB2 framing")
    i=16;grids=[]
    while i<len(raw)-4:
        n=int.from_bytes(raw[i:i+4],"big")
        if n<5 or i+n>len(raw)-4:raise ValueError("section framing")
        if raw[i+4]==3:grids.append(sha(raw[i:i+n]))
        i+=n
    if i!=len(raw)-4 or len(grids)!=1:raise ValueError("grid section identity")
    return grids[0]

def decode(raw,field,h):
    import eccodes as ec
    grid=section3(raw);gid=ec.codes_new_from_message(raw)
    try:
        keys=("centre","dataDate","dataTime","discipline","parameterCategory","parameterNumber","typeOfLevel","stepType","stepUnits","startStep","endStep","units","gridType","numberOfDataPoints","packingType")
        m={}
        for k in keys:
            try:m[k]=ec.codes_get(gid,k)
            except Exception as exc:raise ValueError("required GRIB key "+k+" unavailable: "+type(exc).__name__) from exc
        if (m["centre"]!="kwbc" or (m["dataDate"],m["dataTime"])!=(20261219,1800) or (m["discipline"],m["parameterCategory"])!=(0,4) or m["parameterNumber"] not in FIELDS[field] or m["typeOfLevel"]!="surface" or m["stepType"]!="avg" or m["stepUnits"]!=1 or (m["startStep"],m["endStep"])!=(12,h) or m["units"].replace(" ","") not in ("Wm**-2","Wm-2","W/m^2","W/m2")):
            raise ValueError("metadata identity")
        # NCEP complex spatial differencing (5.3) need not expose packingError.
        # Do not silently substitute a simple-packing error bound.
        error=None
        try:
            v=float(ec.codes_get(gid,"packingError"))
            if math.isfinite(v) and v>=0:error=v
        except Exception:
            pass
        binary=int(ec.codes_get(gid,"binaryScaleFactor"))
        decimal=int(ec.codes_get(gid,"decimalScaleFactor"))
        resolution=2.**binary*10.**(-decimal)
        if not math.isfinite(resolution) or resolution<=0:raise ValueError("packing resolution")
        packing={"binary_scale":binary,"decimal_scale":decimal,"quantization_step_w_m2":resolution,
                 "decoder_packing_error_w_m2":error,"quantization_not_certified_bound":True}
        samples=[]
        for lat,lon in POINTS:
            p=ec.codes_grib_find_nearest(gid,lat,lon)[0];v=float(p["value"])
            if not math.isfinite(v) or not 0<=v<=1600 or p["distance"]>50:raise ValueError("invalid native sample")
            samples.append({"target":[lat,lon],"node":[float(p["lat"]),float(p["lon"])],"value":v,"distance_km":float(p["distance"])})
        return {"metadata":m,"grid_section_sha256":grid,"packing_error":error,"packing":packing,"samples":samples}
    finally:ec.codes_release(gid)

def compare(rows):
    if len(rows)!=10 or any(x["status"]!="DECODED" for x in rows):return []
    if len({x["grid_section_sha256"] for x in rows})!=1:raise ValueError("different grids")
    by={(r["field"],r["lead_h"]):r for r in rows};out=[]
    for i,target in enumerate(POINTS):
        nodes={tuple(r["samples"][i]["node"]) for r in rows}
        if len(nodes)!=1:raise ValueError("different sample nodes")
        values={};errors={};resolution={}
        for f in FIELDS:
            a,b=(by[f,h] for h in LEADS)
            values[f]=2*b["samples"][i]["value"]-a["samples"][i]["value"]
            errors[f]=2*b["packing_error"]+a["packing_error"] if a["packing_error"] is not None and b["packing_error"] is not None else None
            resolution[f]=2*b["packing"]["quantization_step_w_m2"]+a["packing"]["quantization_step_w_m2"]
        direct=values["VBDSF"]+values["NBDSF"];diffuse=values["VDDSF"]+values["NDDSF"]
        residual=values["DSWRF"]-direct-diffuse
        bound=math.fsum(errors.values()) if all(v is not None for v in errors.values()) else None
        conditional_resolution=math.fsum(resolution.values())
        domain=all(0<=v<=1600 for v in values.values())
        scalar=domain and bound is not None and abs(residual)<=bound+1e-8
        status="SCALAR_CLOSURE_COMPATIBLE" if scalar else "CLOSURE_WITHIN_QUANTIZATION_SENSITIVITY_ONLY" if domain and bound is None and abs(residual)<=conditional_resolution+1e-8 else "CLOSURE_OR_DOMAIN_REJECTED"
        out.append({"target":target,"native_node":list(nodes.pop()),"values_w_m2":values,"conditional_packing_errors_w_m2":errors,
                    "beam_horizontal_w_m2":direct,"diffuse_horizontal_w_m2":diffuse,"closure_residual_w_m2":residual,
                    "conditional_closure_envelope_w_m2":bound,"conditional_quantization_sensitivity_w_m2":conditional_resolution,"status":status})
    return out

def run(out):
    out.mkdir(exist_ok=False);idx=out/"pinned-indices";restore_followup(idx)
    rows=[];stopped=False
    for h in LEADS:
        p=idx/f"gfs-sflux-{h:03d}.idx"
        for field,(lo,hi) in ranges(p.read_bytes(),h).items():
            url=f"https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.20261219/18/atmos/gfs.t18z.sfluxgrbf{h:03d}.grib2"
            row={"field":field,"lead_h":h,"url":url,"range":[lo,hi],"index_sha256":sha(p.read_bytes()),"status":"UNKNOWN"}
            if stopped:row["status"]="NOT_ATTEMPTED_AFTER_RATE_LIMIT"
            else:
                try:
                    if rows:time.sleep(10)
                    raw,headers=fetch(url,lo,hi)
                    name=f"{h}-{field}.grib2";(out/name).write_bytes(raw)
                    row.update(file=name,bytes=len(raw),sha256=sha(raw),**headers)
                    row.update(**decode(raw,field,h));row["status"]="DECODED"
                except Exception as exc:
                    row.update(error_type=type(exc).__name__,http_status=getattr(exc,"code",None),reason=str(exc)[:180])
                    if row["http_status"]==429:stopped=True
            rows.append(row)
    d={"schema":"geo-obs-gfs-sflux-range-receipt/0.1","cycle":"2026-12-19T18:00:00Z","target_window_utc":["2026-12-20T09:00:00Z","2026-12-20T12:00:00Z"],
       "rows":rows,"intervals":compare(rows),"operational":False,"physical_validation":False,"ledger_eligible":False,
       "limitations":["Exact original indexed ranges only; no full-file fallback. Conditional packing closure, not forecast uncertainty. No substitution into Dec18 IFS replay."]}
    d["sha256_receipt"]=sha(canonical(d));(out/"receipt.json").write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("GFS",[(x["lead_h"],x["field"],x["status"],x.get("reason")) for x in rows],d["intervals"])

def self_test():
    raw=b"1:0:d=2026121918:DSWRF:surface:12-15 hour ave fcst:\n2:100:d=2026121918:VBDSF:surface:12-15 hour ave fcst:\n3:200:d=2026121918:VDDSF:surface:12-15 hour ave fcst:\n4:300:d=2026121918:NBDSF:surface:12-15 hour ave fcst:\n5:400:d=2026121918:NDDSF:surface:12-15 hour ave fcst:\n6:500:d=2026121918:OTHER:surface:12-15 hour ave fcst:\n"
    assert ranges(raw,15)["NDDSF"]==(400,499)
    try:ranges(raw,18)
    except ValueError:pass
    else:raise AssertionError("wrong interval")
    assert compare([])==[]

def replay(out,archive=None):
    raw=Path(archive).read_bytes() if archive else subprocess.run(["gh","api","repos/bionic0x/meteoportinatx/actions/artifacts/17335097994/zip"],capture_output=True,check=True,timeout=120).stdout
    if len(raw)!=34247307 or sha(raw)!="e3346d3e4e0984b35bb393bbbb7864c7b93d9b4febad243294939b170acbafde":
        raise ValueError("frozen acquisition ZIP identity")
    prefix="geo-obs-gfs-sflux-ranges/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("ZIP integrity")
        d=json.loads(z.read(prefix+"receipt.json"));h=d.pop("sha256_receipt")
        if h!="db37a7519d59cbaf2c6fe0fcd475e05e53f7de340fd82532538e8c72b99a047f" or sha(canonical(d))!=h:raise ValueError("original rejection receipt")
        if len(d["rows"])!=10:raise ValueError("original range count")
        rows=[]
        for x in d["rows"]:
            idx=z.read(prefix+f"pinned-indices/gfs-sflux-{x['lead_h']:03d}.idx")
            if sha(idx)!=x["index_sha256"] or list(ranges(idx,x["lead_h"])[x["field"]])!=x["range"]:raise ValueError("index identity")
            b=z.read(prefix+x["file"])
            if len(b)!=x["bytes"] or sha(b)!=x["sha256"] or len(b)!=x["range"][1]-x["range"][0]+1:raise ValueError("range identity")
            row={k:v for k,v in x.items() if k not in ("status","error_type","http_status","reason")}
            row["original_decode_status"]=x["status"];row["original_decode_error"]=x.get("reason")
            try:
                row.update(**decode(b,x["field"],x["lead_h"]));row["status"]="DECODED"
            except Exception as exc:
                row.update(status="DECODE_REJECTED",error_type=type(exc).__name__,reason=str(exc)[:240])
            rows.append(row)
    result={"schema":"geo-obs-gfs-sflux-frozen-decode/0.1","source_zip_sha256":sha(raw),"original_capture_sha256":h,
            "rows":rows,"intervals":compare(rows),"cycle":d["cycle"],"target_window_utc":d["target_window_utc"],
            "operational":False,"physical_validation":False,"ledger_eligible":False,
            "limitations":["No new provider request. Original decode failures retained. Complex packing may lack a decoder error bound; quantization sensitivity is not a certified bound.","Nearest native sample, no GFS025 equivalence or substitution in IFS replay."]}
    result["sha256_receipt"]=sha(canonical(result))
    with out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False);f.write("\n")
    print("Frozen GFS",[(x["lead_h"],x["field"],x["status"],x.get("reason"),x.get("packing")) for x in rows],result["intervals"])
    return 0 if all(x["status"]=="DECODED" for x in rows) else 2

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");p.add_argument("--replay",action="store_true");p.add_argument("--archive",type=Path);a=p.parse_args()
    if a.self_test:self_test()
    else:
        if not a.out:p.error("--out required")
        if a.replay:raise SystemExit(replay(a.out,a.archive))
        run(a.out)
if __name__=="__main__":main()
