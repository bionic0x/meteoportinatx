#!/usr/bin/env python3
"""Read only pinned public Earth Search XML and exact COG windows; never native SAFE by inference."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import tifffile

from geo_obs_transport import MAX_ASSET_BYTES, MAX_TOTAL_BYTES, RangeReader

ARTIFACT=17337351422
ZIP_SHA="fa98711803e34a9dc6a002aabda7594a793002b18a57937a99a812975760d756"
PAGE="exact-0-sentinel-2-l2a-p1.json"
HOST="sentinel-cogs.s3.us-west-2.amazonaws.com"
IDS=("S2A_31TDG_20210102_0_L2A","S2A_31TDG_20210102_1_L2A")
TILES=("S2A_OPER_MSI_L2A_TL_VGS2_20210102T132923_A028891_T31TDG_N02.14",
       "S2A_OPER_MSI_L2A_TL_S2RP_20230403T191215_A028891_T31TDG_N05.00")
PRODUCTS=("S2A_MSIL2A_20210102T104441_N0214_R008_T31TDG_20210102T132923",
          "S2A_MSIL2A_20210102T104441_N0500_R008_T31TDG_20230403T191215")
BOUNDS=(409300,4688500,410300,4689500)
ORIGIN=(399960,4700040)
ROLES={"scl":"SCL.tif","green":"B03.tif","swir16":"B11.tif","granule_metadata":"granule_metadata.xml"}
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def source():
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],check=True,stdout=subprocess.PIPE,timeout=30).stdout
    if len(b)!=140655 or sha(b)!=ZIP_SHA:raise ValueError("catalogue identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.testzip() is not None:raise ValueError("catalogue CRC")
        d=json.loads(z.read(PAGE))
    rows=[]
    for i,ident in enumerate(IDS):
        f=[x for x in d["features"] if x["id"]==ident]
        if len(f)!=1:raise ValueError("pair identity")
        f=f[0];p=f["properties"]
        if p["s2:product_uri"].removesuffix(".SAFE")!=PRODUCTS[i] or p["s2:granule_id"]!=TILES[i] or p["proj:epsg"]!=32631:raise ValueError("STAC identity")
        for role,filename in ROLES.items():
            expected=f"https://{HOST}/sentinel-s2-l2a-cogs/31/T/DG/2021/1/{ident}/{filename}"
            if f["assets"][role]["href"]!=expected:raise ValueError("unexpected asset URL")
        rows.append(f)
    if rows[0]["properties"]["datetime"]!=rows[1]["properties"]["datetime"]:raise ValueError("different sensing time")
    return rows
class Budget:
    def __init__(self):self.requests=0;self.transferred=0
    def request(self,url,method="GET",headers=None):
        self.requests+=1
        if self.requests>180 or self.transferred>=MAX_TOTAL_BYTES:raise ValueError("run cap")
        u=urlsplit(url)
        if u.scheme!="https" or u.hostname!=HOST or u.query or u.fragment:raise ValueError("asset host")
        r=urlopen(Request(url,headers={"Accept-Encoding":"identity",**(headers or {})},method=method),timeout=30)
        if r.geturl()!=url or r.headers.get("Content-Encoding","identity")!="identity":
            r.close();raise ValueError("asset redirected or encoded")
        return r
class Asset:
    def __init__(self,url,budget):
        self.url=url;self.budget=budget
        with budget.request(url,"HEAD") as r:
            self.size=int(r.headers["Content-Length"]);self.etag=r.headers.get("ETag")
            if r.status!=200 or self.size<=0 or not self.etag:raise ValueError("asset HEAD")
    def get(self,url,token=None,interval=None):
        if url!=self.url:raise ValueError("wrong asset")
        h={"If-Match":self.etag}
        if interval:
            a,b=interval;h["Range"]=f"bytes={a}-{b}";n=b-a+1
        else:n=self.size
        if n>MAX_ASSET_BYTES or n>MAX_TOTAL_BYTES-self.budget.transferred:raise ValueError("byte cap")
        with self.budget.request(url,headers=h) as r:
            if r.status!=(206 if interval else 200) or r.headers.get("ETag")!=self.etag or int(r.headers["Content-Length"])!=n:raise ValueError("response identity")
            if interval and r.headers.get("Content-Range")!=f"bytes {a}-{b}/{self.size}":raise ValueError("range identity")
            raw=r.read(n+1);self.budget.transferred+=len(raw)
            if len(raw)!=n:raise ValueError("length mismatch")
        return raw,self.size if interval else None
def tag_text(root,name,optional=False):
    a=[x.text for x in root.iter() if x.tag.split("}")[-1]==name]
    if optional and not a:return None
    if len(a)!=1 or not a[0]:raise ValueError("ambiguous XML "+name)
    return a[0]
def xml(asset,i):
    b,_=asset.get(asset.url)
    root=ET.fromstring(b)
    if tag_text(root,"TILE_ID")!=TILES[i] or tag_text(root,"HORIZONTAL_CS_CODE")!="EPSG:32631":raise ValueError("XML identity")
    return {"bytes":len(b),"sha256":sha(b),"etag":asset.etag,"tile":TILES[i],
            "l1c_tile":tag_text(root,"L1C_TILE_ID",True),"sensing_time":tag_text(root,"SENSING_TIME")}
def decode_window(f,box,geo=None):
    with tifffile.TiffFile(f) as t:
        p=t.pages[0]
        if not p.is_tiled or p.ndim!=2 or p.samplesperpixel!=1 or p.dtype.kind!="u":raise ValueError("unexpected TIFF layout")
        if geo:
            size,shape=geo
            if tuple(p.shape)!=shape:raise ValueError("shape mismatch")
            scale=p.tags[33550].value;tie=p.tags[33922].value
            if tuple(scale[:2])!=(size,size) or tuple(tie[:5])!=(0,0,0,*ORIGIN):raise ValueError("georeferencing mismatch")
            keys=p.geotiff_tags or {}
            if keys.get("ProjectedCSTypeGeoKey")!=32631:raise ValueError("CRS mismatch")
        r,c,nr,nc=box
        if min(r,c)<0 or r+nr>p.shape[0] or c+nc>p.shape[1]:raise ValueError("window outside")
        result=np.empty((nr,nc),dtype=p.dtype);covered=np.zeros((nr,nc),dtype=bool)
        tw,th=p.tilewidth,p.tilelength;nt=(p.shape[1]+tw-1)//tw
        for y in range(r//th,(r+nr-1)//th+1):
            for x in range(c//tw,(c+nc-1)//tw+1):
                i=y*nt+x;off=p.dataoffsets[i];length=p.databytecounts[i]
                if not off or not 0<length<=MAX_ASSET_BYTES:raise ValueError("tile offset or size")
                f.seek(off);raw=f.read(length)
                arr,idx,_=p.decode(raw,i)
                if arr is None or tuple(idx[2:4])!=(y*th,x*tw):raise ValueError("decoded tile identity")
                arr=arr[0,:,:,0]
                a,b=max(r,y*th),min(r+nr,(y+1)*th);d,e=max(c,x*tw),min(c+nc,(x+1)*tw)
                result[a-r:b-r,d-c:e-c]=arr[a-y*th:b-y*th,d-x*tw:e-x*tw]
                covered[a-r:b-r,d-c:e-c]=True
        if not covered.all():raise ValueError("incomplete window")
        return result
def window(asset,meta,role):
    res=10 if role=="green" else 20
    shape=(10980,10980) if res==10 else (5490,5490)
    if tuple(meta["proj:shape"])!=shape or meta["proj:transform"]!=[res,0,ORIGIN[0],0,-res,ORIGIN[1]]:raise ValueError("STAC grid")
    l,b,r,t=BOUNDS;box=((ORIGIN[1]-t)//res,(l-ORIGIN[0])//res,(t-b)//res,(r-l)//res)
    reader=RangeReader(asset,asset.url,None,asset.size)
    arr=decode_window(reader,box,(res,shape))
    return arr,{"object_size":asset.size,"etag":asset.etag,"bytes_received":reader.bytes_read,
                "ranges":reader.evidence,"window_sha256":sha(arr.astype(arr.dtype.newbyteorder("<")).tobytes()),
                "dtype":str(arr.dtype),"shape":list(arr.shape),"valid_nonzero":int(np.count_nonzero(arr)),
                "stored_min":int(arr.min()),"stored_max":int(arr.max()),"stac_raster_bands":meta["raster:bands"]}
def summarize(a,b):
    if a.shape!=b.shape:raise ValueError("different grid")
    valid=(a!=0)&(b!=0)
    return {"cells":a.size,"common_nonzero":int(valid.sum()),"equal_on_common_nonzero":int(((a==b)&valid).sum()),
            "all_equal":int((a==b).sum()),"physical_truth":False}
def run():
    budget=Budget();result={"schema":"geo-obs-17-paired-cog/1","status":"UNKNOWN","cases":[],
        "physical_validation":False,"ledger_eligible":False,"native_safe_pair_verified":False,
        "raw_range_archived":False,"reflectance_comparison":False}
    arrays=[]
    try:
        for i,f in enumerate(source()):
            row={"product":PRODUCTS[i],"tile":TILES[i],"xml":None,"windows":{},"status":"UNKNOWN"}
            result["cases"].append(row)
            row["xml"]=xml(Asset(f["assets"]["granule_metadata"]["href"],budget),i)
            a={}
            for role in ("scl","green","swir16"):
                m=f["assets"][role];a[role],row["windows"][role]=window(Asset(m["href"],budget),m,role)
            arrays.append(a);row["status"]="REAL_COG_WINDOWS"
        # Preserve the first actual failed receipt; no general tolerance or provider substitution.
        frozen=subprocess.run(["gh","api","repos/bionic0x/meteoportinatx/actions/artifacts/17337242873/zip"],check=True,stdout=subprocess.PIPE,timeout=30).stdout
        if len(frozen)!=6777 or sha(frozen)!="026e8599b0ea1ccf39ffb4fa0e8fe942fec2cda2cb5c72bf3e81d101e605f28a":raise ValueError("first receipt ZIP identity")
        with zipfile.ZipFile(io.BytesIO(frozen)) as z:
            if z.namelist()!=["paired-cog.json"] or z.testzip() is not None:raise ValueError("first receipt CRC")
            old=json.loads(z.read("paired-cog.json"))
        h=old.pop("sha256_receipt")
        if h!="2ea0ce2ac1492718a725d1069ae4c1b7a34e71cf9d05de761922f53b47b4e24e" or sha(canonical(old))!=h or old["status"]!="PARTIAL_OR_BLOCKED" or old["error"]!="ValueError: XML sensing mismatch":raise ValueError("first receipt identity")
        if result["cases"]!=old["cases"]:raise ValueError("source readback changed")
        times=[r["xml"]["sensing_time"] for r in result["cases"]]
        if times!=["2021-01-02T10:49:27.295955Z","2021-01-02T10:49:27.295781Z"]:raise ValueError("unexpected sensing timestamps")
        result["sensing_time_audit"]={"original_timestamps":times,"difference_microseconds":174,
            "exact_timestamp_equality":False,"same_acquisition_key":True,"first_failed_receipt_sha256":h,
            "all_xml_etag_ranges_window_hashes_reproduced":True,"scope":"paired COG processing comparison, not identical L1C processing or physical truth"}
        result["comparison"]={k:summarize(arrays[0][k],arrays[1][k]) for k in arrays[0]}
        a,b=(x["scl"] for x in arrays)
        result["scl_transition"]={str(i):{str(j):int(((a==i)&(b==j)).sum()) for j in range(12)} for i in range(12)}
        if sum(sum(x.values()) for x in result["scl_transition"].values())!=a.size:raise ValueError("unknown SCL classes")
        result["status"]="REAL_COG_WINDOWS"
    except Exception as e:result.update(status="PARTIAL_OR_BLOCKED",error=type(e).__name__+": "+str(e)[:250])
    result.update(provider_requests=budget.requests,provider_bytes=budget.transferred)
    result["sha256_receipt"]=sha(canonical(result))
    return result
def selftest():
    b=io.BytesIO();a=np.arange(4096,dtype=np.uint16).reshape(64,64)
    tifffile.imwrite(b,a,tile=(16,16),compression="deflate");b.seek(0)
    assert np.array_equal(decode_window(b,(13,14,24,29)),a[13:37,14:43])
    assert summarize(a,a)["equal_on_common_nonzero"]==4095
    print("Selected TIFF tile decode and support closure PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if not a.out:p.error("--out required")
        d=run();a.out.write_bytes(canonical(d));print(d["status"],d.get("error",""),d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]=="REAL_COG_WINDOWS" else 2)
