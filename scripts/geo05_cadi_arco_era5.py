#!/usr/bin/env python3
"""Bounded anonymous ARCO-ERA5 radiation capture; regional reanalysis only."""
import argparse
import hashlib
import json
import math
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3/"
FIELDS = ("surface_thermal_radiation_downwards", "surface_solar_radiation_downwards")
POINTS = {"Z9": (42.29265, 1.71498), "Z3": (42.46605, 1.77850)}
START = datetime(2026, 11, 9, tzinfo=timezone.utc)
TIMES = tuple(START+timedelta(hours=i) for i in range(1,13))
MAX_OBJECT = 8*1024*1024
MAX_TOTAL = 128*1024*1024
MAX_REQUESTS = 64
MAX_DECODED = 16*1024*1024


def digest(b):
    return hashlib.sha256(b).hexdigest()


def utc(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    if t.utcoffset() != timedelta(0):
        raise ValueError("Non-UTC source date")
    return t


def coverage(attrs):
    start = utc(attrs["valid_time_start"])
    stable = utc(attrs["valid_time_stop"])
    preliminary = utc(attrs.get("valid_time_stop_era5t", attrs["valid_time_stop"]))
    if start > TIMES[0] or preliminary < TIMES[-1]:
        raise ValueError("Requested date not covered by source metadata")
    return "ERA5_FINAL_BY_METADATA" if stable >= TIMES[-1] else "ERA5T_PRELIMINARY_BY_METADATA"


def decode_time(value, attrs):
    m = re.fullmatch(r"(seconds|minutes|hours|days|milliseconds|microseconds|nanoseconds) since (.+)", attrs["units"])
    if not m or attrs.get("calendar","standard") not in ("standard","gregorian","proleptic_gregorian"):
        raise ValueError("Unsupported CF time coordinate")
    scale={"seconds":1,"minutes":60,"hours":3600,"days":86400,"milliseconds":.001,"microseconds":1e-6,"nanoseconds":1e-9}[m[1]]
    return utc(m[2])+timedelta(seconds=float(value)*scale)


class Reader:
    def __init__(self,out):
        self.out=out
        self.count=0
        self.bytes=0
        self.objects={}
        self.out.mkdir(parents=True,exist_ok=True)

    def read(self,key,fresh=False):
        if not re.fullmatch(r"[A-Za-z0-9_./-]+",key) or ".." in key.split("/"):
            raise ValueError("Unexpected object key")
        name=key+"-after" if fresh else key
        if name in self.objects:
            return (self.out/name).read_bytes()
        if self.count>=MAX_REQUESTS or self.bytes>=MAX_TOTAL:
            raise ValueError("Request budget exhausted")
        limit=min(MAX_OBJECT,MAX_TOTAL-self.bytes)
        self.count+=1
        req=urllib.request.Request(BASE+key,headers={"User-Agent":"MeteoPortinatx-GEO05-research/0.1","Accept-Encoding":"identity"})
        with urllib.request.urlopen(req,timeout=25) as resp:
            if resp.status!=200:
                raise ValueError("Unexpected HTTP status")
            if int(resp.headers.get("Content-Length",0))>limit:
                raise ValueError("Object exceeds byte budget")
            raw=resp.read(limit+1)
            self.bytes+=len(raw)
            if len(raw)>limit:
                raise ValueError("Object exceeds byte budget")
            info={"sha256":digest(raw),"bytes":len(raw),"source_key":key,"etag":resp.headers.get("ETag"),
                  "generation":resp.headers.get("x-goog-generation"),"last_modified":resp.headers.get("Last-Modified")}
        file=self.out/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(raw)
        self.objects[name]=info
        return raw


class Array:
    """Read only explicitly indexed chunks of a Zarr v2 numeric array."""
    def __init__(self,reader,meta,name,dims):
        import numpy as np
        self.reader,self.name=reader,name
        self.spec=meta[name+"/.zarray"]
        self.attrs=meta[name+"/.zattrs"]
        self.shape=tuple(self.spec["shape"])
        self.chunks=tuple(self.spec["chunks"])
        self.dims=tuple(self.attrs["_ARRAY_DIMENSIONS"])
        self.dtype=np.dtype(self.spec["dtype"])
        if self.spec["zarr_format"]!=2 or len(self.shape)!=len(dims) or set(self.dims)!=set(dims) or len(self.chunks)!=len(dims):
            raise ValueError("Unsupported Zarr dimensions")
        if self.dtype.kind not in "iuf" or self.dtype.itemsize>8 or any(type(n)!=int or n<=0 for n in self.shape+self.chunks):
            raise ValueError("Unsupported Zarr dtype or shape")
        if math.prod(self.chunks)*self.dtype.itemsize>MAX_DECODED:
            raise ValueError("Decoded chunk budget exceeded")
        if self.spec.get("order") not in ("C","F") or self.spec.get("dimension_separator",".") not in (".","/"):
            raise ValueError("Unsupported Zarr layout")
        if any(k in self.attrs for k in ("scale_factor","add_offset")):
            raise ValueError("Packed CF data requires separate decoding")
        self.last=None
        self.data=None

    def at(self,indices):
        import numpy as np
        ix=tuple(indices[d] for d in self.dims)
        if any(not 0<=i<n for i,n in zip(ix,self.shape)):
            raise ValueError("Index outside source array")
        chunk=tuple(i//n for i,n in zip(ix,self.chunks))
        offset=tuple(i%n for i,n in zip(ix,self.chunks))
        if self.last!=chunk:
            key=self.name+"/"+self.spec.get("dimension_separator",".").join(str(i) for i in chunk)
            raw=self.reader.read(key)
            compressor=self.spec.get("compressor")
            filters=self.spec.get("filters") or []
            if compressor or filters:
                from numcodecs import get_codec
                if compressor:
                    if compressor.get("id") not in ("blosc","zlib","gzip","zstd"):
                        raise ValueError("Unexpected compressor")
                    raw=get_codec(compressor).decode(raw)
                for f in reversed(filters):
                    if f.get("id") not in ("delta","shuffle","fixedscaleoffset"):
                        raise ValueError("Unexpected filter")
                    raw=get_codec(f).decode(raw)
            a=np.frombuffer(raw,dtype=self.dtype)
            if a.size!=math.prod(self.chunks):
                raise ValueError("Decoded chunk shape mismatch")
            self.data=a.reshape(self.chunks,order=self.spec["order"])
            self.last=chunk
        v=self.data[offset].item()
        fill=self.spec.get("fill_value")
        if not math.isfinite(v) or (isinstance(fill,(int,float)) and v==fill):
            raise ValueError("Missing or nonfinite source value")
        return v


def nearest(values,target):
    return min(range(len(values)),key=lambda i:abs(values[i]-target))


def coords(reader,meta,name,n):
    a=Array(reader,meta,name,(name,))
    if a.shape!=(n,) or math.ceil(n/a.chunks[0])>8:
        raise ValueError("Unexpected coordinate layout")
    v=[a.at({name:i}) for i in range(n)]
    if not all(abs(abs(y-x)-.25)<1e-7 for x,y in zip(v,v[1:])):
        raise ValueError("Unexpected grid spacing")
    return v


def capture(reader):
    raw=reader.read(".zmetadata")
    m=json.loads(raw)
    if m["zarr_consolidated_format"]!=1:
        raise ValueError("Unsupported consolidated metadata")
    meta=m["metadata"]
    attrs=meta[".zattrs"]
    kind=coverage(attrs)
    lat=coords(reader,meta,"latitude",721)
    lon=coords(reader,meta,"longitude",1440)
    t=Array(reader,meta,"time",("time",))
    origin=decode_time(t.at({"time":0}),t.attrs)
    idx=[]
    for hour in TIMES:
        n=(hour-origin).total_seconds()/3600
        if n<0 or int(n)!=n:
            raise ValueError("Unexpected time axis")
        i=int(n)
        if decode_time(t.at({"time":i}),t.attrs)!=hour:
            raise ValueError("Requested UTC label not present")
        idx.append(i)
    points={}
    for s,(la,lo) in POINTS.items():
        i,j=nearest(lat,la),nearest(lon,lo)
        if abs(lat[i]-la)>.125001 or abs(lon[j]-lo)>.125001:
            raise ValueError("Nearest grid point mismatch")
        points[s]={"requested_lat":la,"requested_lon":lo,"grid_lat":lat[i],"grid_lon":lon[j],
                   "latitude_index":i,"longitude_index":j,"fields":{}}
    variables={}
    for k in FIELDS:
        a=Array(reader,meta,k,("time","latitude","longitude"))
        if a.attrs.get("units") not in ("J m**-2","J m-2","J m^-2","J/m^2","J/m²"):
            raise ValueError("Unexpected radiation units")
        if dict(zip(a.dims,a.shape))!={"time":t.shape[0],"latitude":721,"longitude":1440}:
            raise ValueError("Radiation grid mismatch")
        if a.chunks[a.dims.index("time")]!=1:
            raise ValueError("Unexpected time chunk size")
        variables[k]={"metadata":a.attrs,"encoding":a.spec}
        for p in points.values():
            p["fields"][k]=[]
        for n in idx:
            for p in points.values():
                v=a.at({"time":n,"latitude":p["latitude_index"],"longitude":p["longitude_index"]})
                if not 0<=v<=1500*3600:
                    raise ValueError("Radiation outside physical guard")
                p["fields"][k].append(v)
    # The source documentation defines ERA5 hourly accumulation over the
    # hour ending at validity time. No ERA5-Land deaccumulation is applied.
    for p in points.values():
        p["interval_mean_w_m2"]={k:sum(v)/43200 for k,v in p["fields"].items()}
        p["hourly_mean_w_m2"]={k:[x/3600 for x in v] for k,v in p["fields"].items()}
    if digest(reader.read(".zmetadata",fresh=True))!=digest(raw):
        raise ValueError("Metadata changed during capture")
    return {"status":"CAPTURED","source_product":kind,"source_metadata":attrs,
            "metadata_sha256":digest(raw),"validity_utc":[t.isoformat() for t in TIMES],
            "interval_utc":[START.isoformat(),TIMES[-1].isoformat()],"variables":variables,"points":points}


def run(out):
    reader=Reader(out/"raw")
    result={"schema":"geo05-cadi-arco-era5/1","operational":False,"source":BASE,
            "status":"UNKNOWN","actual_melt":None,"actual_runoff":None,
            "limitations":["ERA5 regridded 0.25 degree, not ERA5-Land or a local observation",
                           "Preliminary ERA5T may be revised; unchanged metadata does not prove atomic snapshot",
                           "Hourly ending accumulations, divide once by 3600",
                           "No terrain/height adjustment, no measured snow state or complete energy balance"]}
    try:
        result.update(capture(reader))
    except (OSError,ValueError,TypeError,KeyError,IndexError,OverflowError) as e:
        result.update(status="UNKNOWN",error=type(e).__name__,reason=str(e)[:300],http_status=getattr(e,"code",None))
    result.update(acquired_utc=datetime.now(timezone.utc).isoformat(),requests=reader.count,
                  transfer_bytes=reader.bytes,raw_objects=reader.objects)
    (out/"receipt.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result.get(k) for k in ("status","error","reason","http_status","source_product","requests","transfer_bytes","points")},allow_nan=False))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    run(p.parse_args().out_dir)
