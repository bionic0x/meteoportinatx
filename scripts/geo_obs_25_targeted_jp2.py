#!/usr/bin/env python3
"""Replay exact captured tile-parts; fetch only needed original byte intervals.
Derived single-tile codestreams are NOT original SAFE files. No raw public data.
"""
import argparse, io, json, math, struct, subprocess, zipfile
from pathlib import Path
import numpy as np
from rasterio.io import MemoryFile
from rasterio.windows import from_bounds
from geo_obs_e1b_raster_probe import HTTP, canonical, sha, safe_error, s3_client
from geo_obs_transport import S3Asset, MAX_ASSET_BYTES, MAX_TOTAL_BYTES
import geo_obs_22_native_offset_anchor as anchor

ART=17356081270
ZIP_SHA="e3df890a8918404a82f462536fbd53fe7dddc038188e0d64af29c4974b61fdf8"
RECEIPT_SHA="c4926ecb9682317e257255eb2aaa1b11c65c557a6ad433b2f101b32b99d59b3d"
PREFIX="geo/runs/s2-native-offset-targeted-20261220"
SPECS={"green":((934,1054,100,100),(11,12)), "swir16":((467,527,50,50),(0,))}
class StrictS3(S3Asset):
    def _request(self):
        if self.budget.requests>=180 or self.budget.transferred>=MAX_TOTAL_BYTES:
            raise ValueError("budget exhausted before request")
        self.budget.requests+=1

class Sparse:
    def __init__(self,raw,size):
        self.size=size;self.blocks={}
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names=z.namelist()
            if z.testzip() is not None or len(names)!=len(set(names)):raise ValueError("range archive CRC")
            rows=json.loads(z.read("ranges.json"))
            for r in rows:
                off=r["offset"];b=z.read(f"{off:012d}.bin")
                if off%65536 or off in self.blocks or len(b)!=r["length"] or sha(b)!=r["sha256_range"]:raise ValueError("range identity")
                self.blocks[off]=b
            if len(names)!=len(rows)+1:raise ValueError("range manifest closure")
    def read(self,p,n):
        out=[]
        while n:
            off=p//65536*65536
            if off not in self.blocks:raise ValueError("missing captured range")
            b=self.blocks[off][p-off:p-off+n]
            if not b:raise ValueError("missing captured bytes")
            out.append(b);p+=len(b);n-=len(b)
        return b"".join(out)
    def overlap(self,p,b):
        checked=0
        for off,raw in self.blocks.items():
            l=max(p,off);r=min(p+len(b),off+len(raw))
            if l<r:
                if b[l-p:r-p]!=raw[l-off:r-off]:raise ValueError("original range changed")
                checked+=r-l
        return checked

class Full:
    def __init__(self,b):self.b=b;self.size=len(b)
    def read(self,p,n):
        b=self.b[p:p+n]
        if len(b)!=n:raise ValueError("EOF")
        return b

def index(r):
    pos=0
    for _ in range(32):
        l,t=struct.unpack(">I4s",r.read(pos,8));h=8
        if l==1:l=struct.unpack(">Q",r.read(pos+8,8))[0];h=16
        if l==0 and t==b"jp2c":l=r.size-pos
        if l<h or pos+l>r.size:raise ValueError("invalid box")
        if t==b"jp2c":start=pos+h;end=pos+l;break
        pos+=l
    else:raise ValueError("no codestream")
    if r.read(start,4)!=b"\xff\x4f\xff\x51":raise ValueError("SOC/SIZ")
    l,rs,x,y,xo,yo,xt,yt,xto,yto,cs=struct.unpack(">HH8IH",r.read(start+4,38))
    if (xo,yo,xto,yto,cs)!=(0,0,0,0,1) or l!=41 or not 0<xt<=4096 or not 0<yt<=4096:raise ValueError("unsupported SIZ")
    if r.read(start+42,3)[1:]!=b"\x01\x01":raise ValueError("subsampled component")
    pos=start+4+l
    for _ in range(32):
        m,ll=struct.unpack(">HH",r.read(pos,4))
        if m==0xff90:break
        if m not in (0xff52,0xff5c,0xff64) or ll<2:raise ValueError("main header dependency")
        pos+=2+ll
    else:raise ValueError("no SOT")
    return start,end,pos,(x,y,xt,yt)

def locate(r,targets):
    start,end,pos,(x,y,xt,yt)=index(r)
    first=pos;nx=math.ceil(x/xt);ny=math.ceil(y/yt);seen=set();found={}
    for _ in range(nx*ny):
        b=r.read(pos,12)
        if b[:2]!=b"\xff\x90":raise ValueError("SOT chain")
        l,t,ps,part,n=struct.unpack(">HHIBB",b[2:])
        if l!=10 or ps<14 or pos+ps>end or part!=0 or n!=1 or t in seen or t>=nx*ny:raise ValueError("tile-part contract")
        seen.add(t)
        if t in targets:found[t]=(pos,ps)
        if set(found)==set(targets):break
        pos+=ps
    if set(found)!=set(targets):raise ValueError("target tiles missing")
    return start,first,(x,y,xt,yt),found

def decode(header,raw,geom,tid):
    x,y,xt,yt=geom;nx=math.ceil(x/xt)
    if raw[:2]!=b"\xff\x90" or struct.unpack(">HHIBB",raw[2:12])!=(10,tid,len(raw),0,1):raise ValueError("exact tile part")
    tx=tid%nx*xt;ty=tid//nx*yt;xx=min(tx+xt,x);yy=min(ty+yt,y)
    h=bytearray(header);p=bytearray(raw)
    struct.pack_into(">8I",h,8,xx,yy,tx,ty,xt,yt,tx,ty)
    struct.pack_into(">H",p,4,0)
    derived=bytes(h)+bytes(p)+b"\xff\xd9"
    with MemoryFile(derived,ext=".j2k") as f, f.open() as ds:a=ds.read(1)
    if a.shape!=(yy-ty,xx-tx) or a.dtype.kind not in "iu":raise ValueError("decoded shape/type")
    return a,tx,ty,sha(derived)

def selftest():
    a=np.random.default_rng(42).integers(0,12000,(700,800),dtype=np.uint16)
    with MemoryFile(ext=".jp2") as f:
        with f.open(driver="JP2OpenJPEG",width=800,height=700,count=1,dtype="uint16",BLOCKXSIZE=256,BLOCKYSIZE=256,REVERSIBLE="YES",QUALITY=100,RESOLUTIONS=5) as ds:ds.write(a,1)
        f.seek(0);r=Full(f.read())
    _,_,_,(x,y,xt,yt)=index(r);n=math.ceil(x/xt)*math.ceil(y/yt)
    assert n>1
    s,e,g,targets=locate(r,tuple(range(n)));h=r.read(s,e-s)
    for t,(p,l) in targets.items():
        b,tx,ty,_=decode(h,r.read(p,l),g,t)
        assert np.array_equal(b,a[ty:ty+b.shape[0],tx:tx+b.shape[1]])
    print("Exact independent multiblock synthetic roundtrip:",n)

def source():
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    if len(b)!=9216 or sha(b)!=ZIP_SHA:raise ValueError("failed original receipt identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.namelist()!=["offset-anchor-native.json"] or z.testzip() is not None:raise ValueError("failed original CRC")
        d=json.loads(z.read("offset-anchor-native.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or h!=sha(canonical(d)) or d["status"]!="PARTIAL_OR_BLOCKED":raise ValueError("failed receipt hash")
    return d["cases"][1]

def save(store,name,b):
    h=sha(b);path=f"{PREFIX}/{h}-{name}";store.put(path,b)
    if store.get(path)!=b:raise ValueError("private readback")
    return {"path":path,"bytes":len(b),"sha256":h,"readback_verified":True}

def restored(store,p):
    b=store.get(p["path"])
    if len(b)!=p["bytes"] or sha(b)!=p["sha256"]:raise ValueError("original private identity")
    return b

def role_read(store,http,client,old,role,meta,cog):
    item=old["inventory"][role];backend=StrictS3(client,"eodata",item["key"],item["size"],http)
    used=0;reads=[]
    def get(p,n):
        nonlocal used
        if n<=0 or used+n>MAX_ASSET_BYTES:raise ValueError("role budget")
        b,total=backend.get("",interval=(p,p+n-1))
        if total!=item["size"] or len(b)!=n:raise ValueError("exact range size")
        used+=len(b);reads.append({"offset":p,"length":len(b),"sha256":sha(b),"archive":save(store,role+f"-{p}.bin",b)})
        return b
    if role=="scl":
        if item["size"]>1048576:raise ValueError("no fallback")
        b=get(0,item["size"])
        with MemoryFile(b) as f, f.open() as ds:
            if ds.crs is None or ds.crs.to_epsg()!=32631 or ds.count!=1 or tuple(ds.res)!=(20,20) or (ds.transform.c,ds.transform.f)!=anchor.ORIGIN or ds.transform.b or ds.transform.d:raise ValueError("SCL grid")
            w=from_bounds(*anchor.BOUNDS,ds.transform)
            if any(abs(x-round(x))>1e-6 for x in (w.row_off,w.col_off,w.width,w.height)):raise ValueError("unaligned SCL")
            a=ds.read(1,window=w.round_offsets().round_lengths())
        if a.shape!=(50,50):raise ValueError("SCL shape")
        evidence=[]
    else:
        r=Sparse(restored(store,old["assets"][role]["private_originals"]),item["size"])
        (x,y,w,h),tiles=SPECS[role];s,e,g,targets=locate(r,tiles)
        expected={"green":{11:(10329546,971553),12:(11301099,1069551)},"swir16":{0:(2563,383807)}}[role]
        if targets!=expected:raise ValueError("original SOT locations")
        head=get(0,e);overlap=r.overlap(0,head)
        if head[s:e]!=r.read(s,e-s):raise ValueError("main header changed")
        a=np.zeros((h,w),dtype=np.uint16);support=np.zeros((h,w),dtype=bool);evidence=[]
        for t,(p,n) in targets.items():
            b=get(p,n);matched=r.overlap(p,b)
            if not matched:raise ValueError("no old range overlap")
            tile,tx,ty,digest=decode(head[s:e],b,g,t)
            l=max(x,tx);right=min(x+w,tx+tile.shape[1]);top=max(y,ty);bot=min(y+h,ty+tile.shape[0])
            if not(l<right and top<bot) or support[top-y:bot-y,l-x:right-x].any():raise ValueError("tile geometry")
            a[top-y:bot-y,l-x:right-x]=tile[top-ty:bot-ty,l-tx:right-tx];support[top-y:bot-y,l-x:right-x]=True
            evidence.append({"tile":t,"old_overlap_bytes":matched,"derived_codestream_sha256":digest})
        if not support.all():raise ValueError("incomplete window")
        evidence.append({"header_old_overlap_bytes":overlap})
    h=anchor.hashes(a,role,meta);target=cog["windows"][role]["window_sha256"]
    return {"status":"WINDOW_READ","cells":int(a.size),"candidate_hashes":h,"cog_target_sha256":target,"exact_matches":[k for k,v in h.items() if v==target],"provider_bytes":used,"original_ranges":reads,"tile_evidence":evidence}

def run(private,expected):
    http=HTTP();out={"schema":"geo-obs-25-targeted-jp2/1","status":"UNKNOWN","source_failed_receipt_sha256":RECEIPT_SHA,"physical_validation":False,"ledger_eligible":False,"reflectance_resolved":False,"full_fallback":False,"assets":{}}
    try:
        old=source();cog=anchor.prior()[1];p,raw=anchor.catalogue(http,anchor.PRODUCTS[1])
        if p!=old["parent"]:raise ValueError("SAFE catalogue changed")
        out["selection_sha256"]=sha(canonical(p));out["status"]="CATALOGUE_VERIFIED"
        if private:
            if expected!=out["selection_sha256"]:raise ValueError("selection changed")
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise ValueError("missing approved credentials")
            out["catalogue_archive"]=save(store,"catalogue.json",raw)
            prod=restored(store,old["assets"]["product_xml"]);tile=restored(store,old["assets"]["tile_xml"])
            if sha(tile)!=cog["xml"]["sha256"]:raise ValueError("XML identity")
            meta=anchor.xml_metadata(anchor.xml_root(prod),anchor.xml_root(tile),old["inventory"],cog)
            for role in ("scl","swir16","green"):
                out["assets"][role]=role_read(store,http,client,old,role,meta,cog)
            out["status"]="REAL_TARGETED_CONTRAST"
            a=out["assets"]
            if a["scl"]["exact_matches"]==["native_dn"] and all(a[k]["exact_matches"] and "native_dn" not in a[k]["exact_matches"] for k in ("green","swir16")) and set(a["green"]["exact_matches"])&set(a["swir16"]["exact_matches"]):
                out["reflectance_resolved"]=True;out["scope"]="PB05.00 exact product/window B03/B11 only; offset already applied; clipping unresolved unless distinguishable"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_bytes=http.transferred,provider_requests=http.requests)
    if http.requests>180 or http.transferred>MAX_TOTAL_BYTES:raise ValueError("budget violation")
    out["sha256_receipt"]=sha(canonical(out));return out

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if a.private_archive and not a.expected_selection_sha:p.error("private run requires selection")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_TARGETED_CONTRAST" if a.private_archive else "CATALOGUE_VERIFIED") else 2)
