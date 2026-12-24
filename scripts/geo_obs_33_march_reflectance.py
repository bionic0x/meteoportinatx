#!/usr/bin/env python3
"""March native reflectance on exact frozen FN/TP support, bounded JP2 original ranges only."""
import argparse, io, json, math, subprocess, zipfile
from pathlib import Path
import numpy as np
from scipy.ndimage import maximum_filter, minimum_filter
from geo_obs_16_seasonal_native import exact
from geo_obs_25_targeted_jp2 import index, locate, decode, StrictS3, restored, selftest
from geo_obs_s2_native_contrast import xml_root, one_text, radiometry, array_sha
from geo_obs_s2_morphology_holdout import read_window
from geo_obs_e1b_raster_probe import HTTP, canonical, sha, safe_error, s3_client
from geo_obs_transport import RangeReader, MAX_ASSET_BYTES, MAX_TOTAL_BYTES
ART=17359342929
ZIP_SHA="3b29beef6f9402e434696b0cb48acbab377ad109ba479c53396f51c9c949ac4f"
RECEIPT_SHA="b397d65c951c03ab9a54be59a989bb204f1f6403b75da933aae7270c714fb0a8"
CASE="T31TCH_03"
PRODUCT="S2C_MSIL2A_20250315T104841_N0511_R051_T31TCH_20250315T163619"
BOUNDS=(390440,4711060,391440,4712060)
SENSING="2025-03-15T10:59:36.321167Z"
PREFIX="geo/runs/s2-march-reflectance-20261220"
def source():
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(b)==4241 and sha(b)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        assert z.namelist()==["seasonal-native.json"] and z.testzip() is None
        d=json.loads(z.read("seasonal-native.json"))
    h=d.pop("sha256_receipt");assert h==RECEIPT_SHA==sha(canonical(d))
    c=next(x for x in d["cases"] if x["case"]==CASE)
    assert c["parent"]["name"]==PRODUCT and tuple(c["parent"]["case"][5])==BOUNDS and c["sensing_time"]==SENSING
    return c
def origin(root,res):
    node=next(x for x in root.iter("Geoposition") if x.get("resolution")==str(res))
    x,y,dx,dy=tuple(int(one_text(node,k)) for k in ("ULX","ULY","XDIM","YDIM"))
    assert dx==res and dy==-res
    return x,y,dx,dy
def window_spec(tile,res):
    x,y,_,_=origin(tile,res);l,b,r,t=BOUNDS
    assert all(v%res==0 for v in (l-x,y-t,r-l,t-b))
    return (l-x)//res,(y-t)//res,(r-l)//res,(t-b)//res
def band_key(root,parent,role,res):
    ending=f"/{CASE[:6]}_20250315T104841_{role}_{res}m"
    paths={n.text.strip() for n in root.iter("IMAGE_FILE") if n.text and n.text.strip().endswith(ending)}
    assert len(paths)==1
    rel=paths.pop()+".jp2"
    assert rel.startswith("GRANULE/") and f"/IMG_DATA/R{res}m/" in rel and all(s not in ("",".","..") for s in rel.split("/"))
    return parent["s3_path"].removeprefix("/eodata/")+"/"+rel
def archive_ranges(store,role,rd,item):
    manifest=[{"offset":int(k),"length":len(v),"sha256_range":sha(v)} for k,v in sorted(rd.blocks.items())]
    assert sum(x["length"] for x in manifest)==rd.bytes_read<=MAX_ASSET_BYTES
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in [("ranges.json",canonical(manifest))]+[(f"{k:012d}.bin",v) for k,v in sorted(rd.blocks.items())]:
            zi=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;z.writestr(zi,data)
    b=out.getvalue();h=sha(b);path=f"{PREFIX}/{h}-{role}-ranges.zip"
    store.put(path,b);assert store.get(path)==b
    return {"path":path,"bytes":len(b),"sha256":h,"readback_verified":True,"range_count":len(manifest),"provider_bytes":rd.bytes_read,"object_size":item["size"]}
class Indexed:
    def __init__(self,rd):self.rd=rd;self.size=rd.size
    def read(self,p,n):self.rd.seek(p);return self.rd.read(n)
def extract(store,http,client,key,role,spec):
    http.requests+=1
    h=client.head_object(Bucket="eodata",Key=key);size=h["ContentLength"]
    assert h["ResponseMetadata"]["HTTPStatusCode"]==200 and type(size) is int and size>0 and h.get("ETag")
    item={"key":key,"size":size};backend=StrictS3(client,"eodata",key,size,http)
    assert backend.etag==h["ETag"]
    rd=RangeReader(backend,"",None,size);r=Indexed(rd);x,y,w,hh=spec
    try:
        _,_,_,(nx,ny,xt,yt)=index(r)
        assert nx==ny and nx in (5490,10980) and x>=0 and y>=0 and x+w<=nx and y+hh<=ny
        cols=math.ceil(nx/xt)
        targets=tuple(row*cols+col for row in range(y//yt,(y+hh-1)//yt+1) for col in range(x//xt,(x+w-1)//xt+1))
        s,e,g,parts=locate(r,targets);head=r.read(s,e-s)
        a=np.zeros((hh,w),np.uint16);support=np.zeros(a.shape,bool);evidence=[]
        for tid,(off,n) in parts.items():
            b=r.read(off,n);tile,tx,ty,digest=decode(head,b,g,tid)
            l,rr=max(x,tx),min(x+w,tx+tile.shape[1]);top,bot=max(y,ty),min(y+hh,ty+tile.shape[0])
            assert l<rr and top<bot and not support[top-y:bot-y,l-x:rr-x].any()
            a[top-y:bot-y,l-x:rr-x]=tile[top-ty:bot-ty,l-tx:rr-tx];support[top-y:bot-y,l-x:rr-x]=True
            evidence.append({"tile":tid,"offset":off,"length":n,"derived_sha256":digest})
        assert support.all()
    except Exception:
        # Preserve already received original range blocks even when decoding fails.
        archive_ranges(store,role+"-partial",rd,item)
        raise
    arch=archive_ranges(store,role,rd,item)
    return a,{"status":"WINDOW_READ","key":key,"etag":backend.etag,"spec":list(spec),"parts":evidence,"window_sha256":array_sha(a),"archive":arch}
def masks(store,c,tile):
    o=origin(tile,20);snw,vs=read_window(restored(store,c["assets"]["SNW"]),BOUNDS,o,1);scl,vc=read_window(restored(store,c["assets"]["SCL"]),BOUNDS,o,0);cld,vd=read_window(restored(store,c["assets"]["CLD"]),BOUNDS,o,1)
    assert {"SNW":array_sha(snw),"SCL":array_sha(scl),"CLD":array_sha(cld),"SNW_valid":sha(vs.astype("uint8").tobytes()),"SCL_valid":sha(vc.astype("uint8").tobytes()),"CLD_valid":sha(vd.astype("uint8").tobytes())}==c["window_hashes"]
    center=lambda a:a[1:-1,1:-1]
    halo=lambda a:center(minimum_filter(a.astype("uint8"),size=3,mode="constant",cval=0)).astype(bool)
    pred=center(maximum_filter(snw,size=3,mode="constant",cval=0))>=80
    gate=halo(vs&(snw>=0)&(snw<=100))&vc&np.isin(scl,[4,5,11])&halo(vd&(cld>=0)&(cld<20))
    fn=gate&(scl==11)&~pred;tp=gate&(scl==11)&pred
    assert fn.sum()==479 and tp.sum()==1113
    return fn,tp
def statistics(g,s,meta,fn,tp):
    # All four native B03 samples required; apply actual XML offset once. No retrospective thresholds.
    okg=(g!=0)&(g!=65535);oks=(s!=0)&(s!=65535)
    g2=g.reshape(50,2,50,2).mean(axis=(1,3));valid=okg.reshape(50,2,50,2).all(axis=(1,3))&oks
    q=meta["boa_quantification_value"];a=(g2+meta["boa_add_offset"]["B03"])/q;b=(s+meta["boa_add_offset"]["B11"])/q
    valid&=(a>=0)&(b>=0)&(a+b>1e-8)
    nd=np.divide(a-b,a+b,out=np.full_like(a,np.nan),where=valid)
    out={}
    for name,m in (("FN",fn),("TP",tp)):
        use=m&valid
        stats=lambda v:{"median":float(np.median(v[use])),"p25":float(np.quantile(v[use],.25)),"p75":float(np.quantile(v[use],.75))} if use.any() else None
        out[name]={"n":int(m.sum()),"valid_reflectance":int(use.sum()),"B03":stats(a),"B11":stats(b),"NDSI":stats(nd),"ndsi_ge_0_4":int((use&(nd>=.4)).sum())}
    return out
def run(private,expected):
    http=HTTP();out={"schema":"geo-obs33-march-reflectance/1","case":CASE,"source_receipt_sha256":RECEIPT_SHA,"physical_validation":False,"ledger_eligible":False,"full_fallback":False,"assets":{}}
    try:
        c=source();p=exact(http,PRODUCT,"T31TCH","03")
        assert all(canonical(p[k])==canonical(c["parent"][k]) for k in ("id","name","s3_path","case"))
        out["selection_sha256"]=sha(canonical({k:p[k] for k in ("id","name","s3_path","case")}));out["status"]="CATALOGUE_VERIFIED"
        if private:
            assert expected==out["selection_sha256"]
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            product=xml_root(restored(store,c["assets"]["product_xml"]));tile=xml_root(restored(store,c["assets"]["tile_xml"]))
            assert one_text(tile,"SENSING_TIME")==SENSING
            meta=radiometry(product);assert meta["processing_baseline"]=="05.11" and meta["boa_quantification_value"]==10000
            fn,tp=masks(store,c,tile);arrays={}
            for role,res in (("B03",10),("B11",20)):
                arrays[role],out["assets"][role]=extract(store,http,client,band_key(product,p,role,res),role,window_spec(tile,res))
            out.update(status="REAL_NATIVE_REFLECTANCE_DIAGNOSTIC",radiometry=meta,statistics=statistics(arrays["B03"],arrays["B11"],meta,fn,tp))
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_bytes=http.transferred,provider_requests=http.requests)
    assert http.transferred<=MAX_TOTAL_BYTES and http.requests<=180
    out["sha256_receipt"]=sha(canonical(out));return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if not a.out or (a.private_archive and not a.expected_selection_sha):p.error("output and protected selection required")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_REFLECTANCE_DIAGNOSTIC" if a.private_archive else "CATALOGUE_VERIFIED") else 2)
