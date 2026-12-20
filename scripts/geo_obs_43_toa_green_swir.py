#!/usr/bin/env python3
"""Resume only B03 and B11 from exact protected L1C lineage, with ETag-verified cache."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import numpy as np
import geo_obs_41_l1c_toa as l
from geo_obs_25_targeted_jp2 import locate, decode, restored
from geo_obs_e1b_raster_probe import HTTP, canonical, sha, safe_error, s3_client
from geo_obs_s2_native_contrast import array_sha
from geo_obs_transport import MAX_TOTAL_BYTES, MAX_ASSET_BYTES
ART=17363173446
ZIP_SHA="211b4a1f876d70d15733f06b5f3c454505b6be190b05c37a4ec1948ed762a1c2"
OLD_SHA="f211c58472fd01620f584e4048214dda77080a099154f4ab0a5ec59237d86c24"
B03_PARTIAL="6b4ac599e4f82cf572f117c4979bea86656091a756f92de06ed1e11f420b9781"
BANDS=("B03","B11")
def prior():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(raw)==1664 and sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["march-l1c-toa.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==OLD_SHA==sha(canonical(d))
    assert d["status"]=="PARTIAL_OR_BLOCKED" and d["provider_requests"]==180 and set(d["assets"])=={"B02","B03"}
    assert d["assets"]["B02"]["status"]=="WINDOW_READ" and d["assets"]["B03"]["archive"]["sha256"]==B03_PARTIAL
    return d
def load(raw,ref):
    assert len(raw)==ref["bytes"] and sha(raw)==ref["sha256"]
    blocks={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        rows=json.loads(z.read("ranges.json"));assert len(rows)==ref["range_count"]
        assert set(z.namelist())=={"ranges.json"}|{x["member"] for x in rows}
        for x in rows:
            p,n=x["offset"],x["length"];b=z.read(x["member"])
            assert 0<=p<p+n<=ref["object_size"] and len(b)==n and sha(b)==x["sha256"] and (p,n) not in blocks
            for (a,k),v in blocks.items():
                lo,hi=max(a,p),min(a+k,p+n)
                if lo<hi:assert v[lo-a:hi-a]==b[lo-p:hi-p]
            blocks[p,n]=b
    assert sum(map(len,blocks.values()))==ref["provider_bytes"]<=MAX_ASSET_BYTES
    return blocks
class Offline:
    def __init__(self,blocks,size):self.blocks,self.size=blocks,size
    def read(self,p,n):
        for (off,k),b in self.blocks.items():
            if off<=p and p+n<=off+k:return b[p-off:p-off+n]
        raise ValueError("missing archived range")
def replay(store,a):
    ref=a["archive"];r=Offline(load(restored(store,ref),ref),ref["object_size"])
    x,y,w,h=a["spec"];s,e,g,parts=locate(r,tuple(p["tile"] for p in a["parts"]))
    out=np.zeros((h,w),np.uint16);support=np.zeros(out.shape,bool)
    for p in a["parts"]:
        tid=p["tile"];off,n=parts[tid];assert (off,n)==(p["offset"],p["length"])
        v,tx,ty,digest=decode(r.read(s,e-s),r.read(off,n),g,tid);assert digest==p["derived_sha256"]
        ll,rr=max(x,tx),min(x+w,tx+v.shape[1]);top,bot=max(y,ty),min(y+h,ty+v.shape[0])
        assert ll<rr and top<bot and not support[top-y:bot-y,ll-x:rr-x].any()
        out[top-y:bot-y,ll-x:rr-x]=v[top-ty:bot-ty,ll-tx:rr-tx];support[top-y:bot-y,ll-x:rr-x]=True
    assert support.all() and array_sha(out)==a["window_sha256"]
    return out
def run(private,expected):
    http=HTTP();out={"schema":"geo-obs43-toa-green-swir/1","source_failed_receipt_sha256":OLD_SHA,"physical_validation":False,"ledger_eligible":False,"full_fallback":False,"assets":{}}
    try:
        d=prior();c=l.m.source();ps,raw=l.catalogue(http)
        assert ps==d["candidates"] and len(ps)==1 and ps[0]==d["exact_parent"]
        out.update(status="CATALOGUE_VERIFIED",selection_sha256=sha(canonical(ps)))
        assert out["selection_sha256"]==d["selection_sha256"]
        if private:
            assert expected==out["selection_sha256"]
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            meta=d["candidate_metadata"][0];p=ps[0];root=l.m.xml_root(restored(store,meta["product_xml"]));tile=l.m.xml_root(restored(store,meta["tile_xml"]))
            l2t=l.m.xml_root(restored(store,c["assets"]["tile_xml"]))
            assert l.m.one_text(tile,"TILE_ID")==l.m.one_text(l2t,"L1C_TILE_ID")==l.TILE
            assert l.m.one_text(tile,"SENSING_TIME")==l.m.one_text(l2t,"SENSING_TIME")==l.m.SENSING
            assert l.m.one_text(root,"PRODUCT_URI")==p["Name"] and l.m.one_text(root,"PROCESSING_BASELINE")=="05.11"
            assert all(l.m.origin(tile,res)==l.m.origin(l2t,res) for res in (10,20))
            q,offs=l.radiometry(root);assert {"quantification":q,"offsets":offs}==d["radiometry"]
            fn,tp=l.m.masks(store,c,l2t);arrays={"B02":replay(store,d["assets"]["B02"])}
            ref=d["assets"]["B03"]["archive"];cache=load(restored(store,ref),ref);assert len(cache)==69
            # Reuse only the exact prior object's pinned ETag and size; any mismatch fails closed.
            original=l.Direct;old_archive=l.archive
            class Resume(original):
                def __init__(self,a):
                    super().__init__(a);self.reused=0
                    if a.key.endswith("_B03.jp2"):
                        assert a.size==ref["object_size"] and a.etag==ref["etag"]
                        self.blocks.update(cache);self.used=sum(map(len,cache.values()));self.reused=self.used
                def read(self,p,n):
                    b=super().read(p,n)
                    for (a,k),v in self.blocks.items():
                        lo,hi=max(a,p),min(a+k,p+n)
                        if lo<hi:assert v[lo-a:hi-a]==b[lo-p:hi-p]
                    return b
            def archived(store,r,name):
                a=old_archive(store,r,name)
                a["prior_reused_bytes"]=r.reused;a["new_provider_bytes"]=r.used-r.reused
                return a
            l.Direct=Resume;l.archive=archived;l.PREFIX="geo/runs/s2-march-toa-green-swir-20261220"
            out.update(exact_parent=p,b02_window_sha256=d["assets"]["B02"]["window_sha256"],b02_provider_requests=0,previous_b03_partial_sha256=B03_PARTIAL,radiometry=d["radiometry"])
            for band in BANDS:
                a,rec=l.extract(http,client,store,p,root,tile,band);out["assets"][band]=rec
                if a is None:break
                arrays[band]=a
            if len(arrays)==3:
                out.update(status="REAL_NATIVE_TOA_GREEN_SWIR",statistics=l.stats(arrays,q,offs,fn,tp),snw_exact_reconstruction=False)
            else:out["status"]="PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_bytes=http.transferred,provider_requests=http.requests)
    assert http.requests<=180 and http.transferred<=MAX_TOTAL_BYTES
    out["sha256_receipt"]=sha(canonical(out));return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:l.m.selftest()
    else:
        if not a.out or (a.private_archive and not a.expected_selection_sha):p.error("output and protected selection required")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_TOA_GREEN_SWIR" if a.private_archive else "CATALOGUE_VERIFIED") else 2)
