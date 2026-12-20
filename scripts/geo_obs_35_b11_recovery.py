#!/usr/bin/env python3
"""B11-only recovery. Fresh conditional reads, never splice unpinned B11 ranges."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import numpy as np
import geo_obs_33_march_reflectance as m
from geo_obs_25_targeted_jp2 import Sparse, locate, decode, restored
from geo_obs_e1b_raster_probe import HTTP, canonical, sha, safe_error, s3_client
from geo_obs_s2_native_contrast import array_sha
from geo_obs_transport import MAX_TOTAL_BYTES
ART=17361587732
ZIP_SHA="283b318a4b8f78c6f08acff028e91a481716e02a0539477cf89dce0436fca3e3"
OLD_SHA="b513ff39bc2a83576628c48d49b5a1c185e06b7986833f454283fac74880219b"
PARTIAL_SHA="266b05112b19b3cb2647011bad54c1f1e31d271b735b1a8533ae98bb2b755c49"
PARTIAL_PATH=m.PREFIX+"/"+PARTIAL_SHA+"-B11-partial-ranges.zip"
def old():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(raw)==998 and sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["march-reflectance-native.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==OLD_SHA==sha(canonical(d))
    assert d["status"]=="PARTIAL_OR_BLOCKED" and d["provider_requests"]==180 and set(d["assets"])=={"B03"}
    return d
def reconstruct(raw,a):
    r=Sparse(raw,a["archive"]["object_size"])
    x,y,w,h=a["spec"];s,e,g,parts=locate(r,tuple(p["tile"] for p in a["parts"]))
    out=np.zeros((h,w),np.uint16);support=np.zeros(out.shape,bool)
    for p in a["parts"]:
        tid=p["tile"];off,n=parts[tid]
        assert (off,n)==(p["offset"],p["length"])
        tile,tx,ty,digest=decode(r.read(s,e-s),r.read(off,n),g,tid)
        assert digest==p["derived_sha256"]
        l,rr=max(x,tx),min(x+w,tx+tile.shape[1]);top,bot=max(y,ty),min(y+h,ty+tile.shape[0])
        assert l<rr and top<bot and not support[top-y:bot-y,l-x:rr-x].any()
        out[top-y:bot-y,l-x:rr-x]=tile[top-ty:bot-ty,l-tx:rr-tx]
        support[top-y:bot-y,l-x:rr-x]=True
    assert support.all() and array_sha(out)==a["window_sha256"]
    return out,r
def run(private,expected):
    http=HTTP();out={"schema":"geo-obs35-b11-recovery/1","source_failed_receipt_sha256":OLD_SHA,"physical_validation":False,"ledger_eligible":False,"full_fallback":False,"assets":{}}
    try:
        d=old();c=m.source();p=m.exact(http,m.PRODUCT,"T31TCH","03")
        assert all(canonical(p[k])==canonical(c["parent"][k]) for k in ("id","name","s3_path","case"))
        out["selection_sha256"]=sha(canonical({k:p[k] for k in ("id","name","s3_path","case")}))
        assert out["selection_sha256"]==d["selection_sha256"]
        out["status"]="CATALOGUE_VERIFIED"
        if private:
            assert expected==out["selection_sha256"]
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            prod=m.xml_root(restored(store,c["assets"]["product_xml"]));tile=m.xml_root(restored(store,c["assets"]["tile_xml"]))
            assert m.one_text(tile,"SENSING_TIME")==m.SENSING
            meta=m.radiometry(prod);assert meta["processing_baseline"]=="05.11" and meta["boa_quantification_value"]==10000
            fn,tp=m.masks(store,c,tile)
            a=d["assets"]["B03"];assert m.band_key(prod,p,"B03",10)==a["key"] and list(m.window_spec(tile,10))==a["spec"]
            g,_=reconstruct(restored(store,a["archive"]),a)
            partial=store.get(PARTIAL_PATH);assert len(partial)==3678409 and sha(partial)==PARTIAL_SHA
            m.PREFIX="geo/runs/s2-march-b11-recovery-20261220"
            sw,b=m.extract(store,http,client,m.band_key(prod,p,"B11",20),"B11",m.window_spec(tile,20))
            out["assets"]["B11"]=b
            # B11 partial receipt lacked ETag; do not reuse bytes. All prior blocks must match fresh reads.
            prev=Sparse(partial,b["archive"]["object_size"]);fresh=Sparse(restored(store,b["archive"]),b["archive"]["object_size"])
            assert len(prev.blocks)==56 and all(fresh.blocks.get(k)==v for k,v in prev.blocks.items())
            out.update(status="REAL_NATIVE_B11_RECOVERY",b03_window_sha256=a["window_sha256"],b03_provider_requests=0,previous_partial_sha256=PARTIAL_SHA,previous_overlap_bytes=sum(map(len,prev.blocks.values())),radiometry=meta,statistics=m.statistics(g,sw,meta,fn,tp))
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_bytes=http.transferred,provider_requests=http.requests)
    assert http.transferred<=MAX_TOTAL_BYTES and http.requests<=180
    out["sha256_receipt"]=sha(canonical(out));return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:m.selftest()
    else:
        if not a.out or (a.private_archive and not a.expected_selection_sha):p.error("output and protected selection required")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_B11_RECOVERY" if a.private_archive else "CATALOGUE_VERIFIED") else 2)
