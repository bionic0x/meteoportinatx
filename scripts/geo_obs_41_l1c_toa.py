#!/usr/bin/env python3
"""Identify exact L1C parent by tile XML; bounded TOA native range reads and GIPP inventory."""
import argparse, io, json, math, re, tarfile, zipfile
from pathlib import Path
from urllib.parse import urlencode
import numpy as np
import geo_obs_33_march_reflectance as m
from geo_obs_25_targeted_jp2 import StrictS3, index, locate, decode, restored
from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, sha, safe_error, s3_client
from geo_obs_s2_native_contrast import array_sha
from geo_obs_transport import MAX_TOTAL_BYTES, MAX_ASSET_BYTES
PREFIX="geo/runs/s2-march-l1c-toa-20261220"
STEM="S2C_MSIL1C_20250315T104841_N0511_R051_T31TCH_"
TILE="S2C_OPER_MSI_L1C_TL_2CPS_20250315T142918_A002738_T31TCH_N05.11"
GIPP="S2__OPER_GIP_L2ACSC_MPC__20220121T000003_V20220125T022000_21000101T000000_B00"
BANDS={"B02":(1,10),"B03":(2,10),"B04":(3,10),"B08":(7,10),"B11":(11,20)}
def request(http):
    if http.requests>=180:raise ValueError("request cap")
    http.requests+=1
def catalogue(http):
    filt="Collection/Name eq 'SENTINEL-2' and startswith(Name,'"+STEM+"')"
    raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":filt,"$select":"Id,Name,S3Path,ContentDate,Online","$top":10}))
    d=json.loads(raw);rows=d["value"]
    assert 0<len(rows)<=3 and not d.get("@odata.nextLink") and not d.get("@OData.nextLink")
    for p in rows:
        n=p["Name"];assert re.fullmatch(STEM+r"\d{8}T\d{6}\.SAFE",n)
        assert p["S3Path"].startswith("/eodata/Sentinel-2/MSI/L1C") and p["S3Path"].endswith("/"+n)
        assert p["ContentDate"]["Start"].startswith("2025-03-15")
    assert len({p["Id"] for p in rows})==len(rows)
    return sorted(rows,key=lambda x:x["Name"]),raw
def save(store,name,raw):
    h=sha(raw);p=f"{PREFIX}/{h}-{name}";store.put(p,raw)
    assert store.get(p)==raw
    return {"path":p,"bytes":len(raw),"sha256":h,"readback_verified":True}
def backend(http,client,key):
    request(http);h=client.head_object(Bucket="eodata",Key=key);n=h["ContentLength"]
    assert h["ResponseMetadata"]["HTTPStatusCode"]==200 and type(n) is int and n>0 and h.get("ETag")
    a=StrictS3(client,"eodata",key,n,http);assert a.etag==h["ETag"];return a
def small(http,client,store,key,name,limit=1048576):
    a=backend(http,client,key)
    raw,_=a.get("",limit=limit)
    return raw,save(store,name,raw)
def metadata(http,client,store,p):
    prefix=p["S3Path"].removeprefix("/eodata/")
    raw,pr=small(http,client,store,prefix+"/MTD_MSIL1C.xml","MTD_MSIL1C.xml")
    root=m.xml_root(raw);assert m.one_text(root,"PRODUCT_URI")==p["Name"] and m.one_text(root,"PROCESSING_BASELINE")=="05.11"
    paths=[x.text.strip() for x in root.iter("IMAGE_FILE") if x.text and x.text.strip().endswith("_B03")]
    assert len(paths)==1 and paths[0].startswith("GRANULE/") and "/IMG_DATA/" in paths[0]
    gran=paths[0].split("/IMG_DATA/")[0]
    tl,tref=small(http,client,store,prefix+"/"+gran+"/MTD_TL.xml","MTD_TL-L1C.xml")
    tile=m.xml_root(tl);tid=m.one_text(tile,"TILE_ID")
    return root,tile,{"product_xml":pr,"tile_xml":tref,"tile_id":tid,"sensing_time":m.one_text(tile,"SENSING_TIME")}
def radiometry(root):
    q=float(m.one_text(root,"QUANTIFICATION_VALUE"))
    offsets={int(x.get("band_id")):float(x.text) for x in root.iter("RADIO_ADD_OFFSET")}
    assert q==10000 and set(offsets)==set(range(13)) and all(math.isfinite(v) for v in offsets.values())
    return q,{b:offsets[i] for b,(i,_) in BANDS.items()}
class Direct:
    """Read only needed marker/header bytes and compressed tile-parts, not 64KiB per marker."""
    def __init__(self,a):
        self.a=a;self.size=a.size;self.blocks={};self.used=0
    def read(self,p,n):
        if not (0<=p and n>0 and p+n<=self.size):raise ValueError("range bounds")
        for (off,l),b in self.blocks.items():
            if off<=p and p+n<=off+l:return b[p-off:p-off+n]
        if self.used+n>MAX_ASSET_BYTES:raise ValueError("asset cap")
        raw,total=self.a.get("",interval=(p,p+n-1))
        assert total==self.size and len(raw)==n
        self.blocks[(p,n)]=raw;self.used+=n
        return raw
def archive(store,r,name):
    out=io.BytesIO()
    rows=[{"offset":p,"length":n,"sha256":sha(b),"member":f"{p:012d}-{n:08d}.bin"} for (p,n),b in sorted(r.blocks.items())]
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("ranges.json",canonical(rows))
        for row in rows:z.writestr(row["member"],r.blocks[(row["offset"],row["length"])])
    return {**save(store,name,out.getvalue()),"range_count":len(rows),"provider_bytes":r.used,"object_size":r.size,"etag":r.a.etag}
def extract(http,client,store,p,root,tile,band):
    paths=[x.text.strip() for x in root.iter("IMAGE_FILE") if x.text and x.text.strip().endswith("_"+band)]
    assert len(paths)==1 and paths[0].startswith("GRANULE/") and "/IMG_DATA/" in paths[0] and all(x not in ("",".","..") for x in paths[0].split("/"))
    key=p["S3Path"].removeprefix("/eodata/")+"/"+paths[0]+".jp2"
    a=backend(http,client,key);r=Direct(a)
    x,y,w,h=m.window_spec(tile,BANDS[band][1]);out=np.zeros((h,w),np.uint16);support=np.zeros(out.shape,bool);ev=[]
    try:
        # Seed header cache; exact first 4096 bytes, no full fallback.
        r.read(0,min(4096,r.size))
        _,_,_,(nx,ny,xt,yt)=index(r)
        assert nx==ny and nx in (5490,10980) and 0<=x<x+w<=nx and 0<=y<y+h<=ny
        cols=math.ceil(nx/xt);targets=tuple(row*cols+col for row in range(y//yt,(y+h-1)//yt+1) for col in range(x//xt,(x+w-1)//xt+1))
        s,e,g,parts=locate(r,targets);head=r.read(s,e-s)
        for tid,(off,n) in parts.items():
            b=r.read(off,n);v,tx,ty,digest=decode(head,b,g,tid)
            l,rr=max(x,tx),min(x+w,tx+v.shape[1]);top,bot=max(y,ty),min(y+h,ty+v.shape[0])
            assert l<rr and top<bot and not support[top-y:bot-y,l-x:rr-x].any()
            out[top-y:bot-y,l-x:rr-x]=v[top-ty:bot-ty,l-tx:rr-tx];support[top-y:bot-y,l-x:rr-x]=True
            ev.append({"tile":tid,"offset":off,"length":n,"derived_sha256":digest})
        assert support.all()
    except Exception as e:
        return None,{"status":"PARTIAL_OR_BLOCKED","archive":archive(store,r,band+"-partial-ranges.zip"),**safe_error(e)}
    return out,{"status":"WINDOW_READ","key":key,"spec":[x,y,w,h],"window_sha256":array_sha(out),"parts":ev,"archive":archive(store,r,band+"-ranges.zip")}
def gipp(http,client,store,c):
    prefix=c["parent"]["s3_path"].removeprefix("/eodata/")
    found=[]
    for sub in ("AUX_DATA/","DATASTRIP/"):
        request(http);d=client.list_objects_v2(Bucket="eodata",Prefix=prefix+"/"+sub,MaxKeys=100)
        if d.get("IsTruncated"):raise ValueError("GIPP inventory truncated")
        for a in d.get("Contents",[]):
            key=a["Key"]
            if GIPP in key or key.endswith("/GIPP.tar"):found.append({"key":key,"size":a["Size"]})
    out={"status":"EXACT_GIPP_NOT_AVAILABLE","candidates":found,"declared_name":GIPP,"version":"21202"}
    for a in found:
        if not 0<a["size"]<=MAX_ASSET_BYTES:continue
        raw,rec=small(http,client,store,a["key"],"GIPP-original-"+Path(a["key"]).name,MAX_ASSET_BYTES)
        if a["key"].endswith(".tar"):
            with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as t:
                members=[x for x in t.getmembers() if x.isfile() and GIPP in Path(x.name).name]
                if len(members)!=1:continue
                if members[0].size>1048576:raise ValueError("GIPP member cap")
                b=t.extractfile(members[0]).read(1048577)
                assert len(b)==members[0].size
                out.update(status="EXACT_NAMED_GIPP_MEMBER",archive=rec,member=save(store,Path(members[0].name).name,b))
        else:
            out.update(status="EXACT_NAMED_GIPP_OBJECT",archive=rec)
    return out
def stats(arrays,q,offs,fn,tp):
    v=np.ones((50,50),bool);f={}
    for b,a in arrays.items():
        valid=(a>0)&(a<=32767)
        if BANDS[b][1]==10:
            v&=valid.reshape(50,2,50,2).all(axis=(1,3));a=a.reshape(50,2,50,2).mean(axis=(1,3))
        else:v&=valid
        f[b]=(a+offs[b])/q
    a,b=f["B03"],f["B11"];v&=(a>=0)&(b>=0)&(a+b>1e-8)
    f["NDSI_TOA"]=np.divide(a-b,a+b,out=np.full_like(a,np.nan),where=v)
    out={}
    for name,mk in (("FN",fn),("TP",tp)):
        use=mk&v
        out[name]={"n":int(mk.sum()),"valid":int(use.sum()),"fields":{k:{"median":float(np.median(a[use])),"p25":float(np.quantile(a[use],.25)),"p75":float(np.quantile(a[use],.75))} if use.any() else None for k,a in f.items()},"NDSI_ge_0_4":int((use&(f["NDSI_TOA"]>=.4)).sum())}
    return out
def run(private,expected):
    http=HTTP();out={"schema":"geo-obs41-exact-l1c-toa/1","source_receipt_sha256":m.RECEIPT_SHA,"expected_tile_id":TILE,"physical_validation":False,"ledger_eligible":False,"full_fallback":False,"assets":{}}
    try:
        c=m.source();ps,raw=catalogue(http);out.update(candidates=ps,selection_sha256=sha(canonical(ps)),status="CATALOGUE_CANDIDATES_VERIFIED")
        if private:
            assert expected==out["selection_sha256"]
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            out["catalogue_archive"]=save(store,"l1c-catalogue.json",raw)
            l2p=m.xml_root(restored(store,c["assets"]["product_xml"]));l2t=m.xml_root(restored(store,c["assets"]["tile_xml"]))
            assert m.one_text(l2t,"L1C_TILE_ID")==TILE and m.one_text(l2t,"SENSING_TIME")==m.SENSING
            assert [(x.text.strip(),x.get("version")) for x in l2p.iter("GIPP_FILENAME") if x.get("type")=="GIP_L2ACSC"]==[(GIPP,"21202")]
            matches=[];out["candidate_metadata"]=[]
            for p in ps:
                root,tile,rec=metadata(http,client,store,p);out["candidate_metadata"].append(rec)
                if rec["tile_id"]==TILE and rec["sensing_time"]==m.SENSING:matches.append((p,root,tile))
            assert len(matches)==1
            p,root,tile=matches[0];out["exact_parent"]=p
            assert m.one_text(tile,"HORIZONTAL_CS_CODE")=="EPSG:32631" and all(m.origin(tile,res)==m.origin(l2t,res) for res in (10,20))
            q,offs=radiometry(root);out["radiometry"]={"quantification":q,"offsets":offs}
            try:out["gipp"]=gipp(http,client,store,c)
            except Exception as e:out["gipp"]={"status":"UNKNOWN",**safe_error(e)}
            fn,tp=m.masks(store,c,l2t);arrays={}
            for band in BANDS:
                a,rec=extract(http,client,store,p,root,tile,band);out["assets"][band]=rec
                if a is None:break
                arrays[band]=a
            if len(arrays)==len(BANDS):
                out.update(status="REAL_NATIVE_TOA_DIAGNOSTIC",statistics=stats(arrays,q,offs,fn,tp),snw_exact_reconstruction=False)
            else:out["status"]="PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_requests=http.requests,provider_bytes=http.transferred)
    assert http.requests<=180 and http.transferred<=MAX_TOTAL_BYTES
    out["sha256_receipt"]=sha(canonical(out));return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:m.selftest()
    else:
        if not a.out or (a.private_archive and not a.expected_selection_sha):p.error("output and protected selection required")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_TOA_DIAGNOSTIC" if a.private_archive else "CATALOGUE_CANDIDATES_VERIFIED") else 2)
