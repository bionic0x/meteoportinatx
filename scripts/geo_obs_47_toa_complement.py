#!/usr/bin/env python3
"""Distinct TOA complements: 20m B05/B12 snow filters; 10m B08 comparison.
Never substitute B08 for B8A. Each invocation has the existing hard transport limits."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import numpy as np
import geo_obs_41_l1c_toa as l
import geo_obs_43_toa_green_swir as prev
from geo_obs_25_targeted_jp2 import restored
from geo_obs_e1b_raster_probe import HTTP, canonical, sha, safe_error, s3_client
from geo_obs_transport import MAX_TOTAL_BYTES
ART=17364225678
ZIP_SHA="f000e3bf975a9cbcdd951affc504809966ae36398924cca9a0cd8ebd094c4aa3"
RECEIPT_SHA="1f4380a5f0ba129d8dc584800fcee8bdd1912002022fe81015b4a17620dfc273"
GROUPS={"snow20":{"B05":(4,20),"B12":(12,20)},"wide10":{"B08":(7,10)}}
def source():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(raw)==1789 and sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["march-toa-green-swir.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==RECEIPT_SHA==sha(canonical(d))
    assert d["status"]=="REAL_NATIVE_TOA_GREEN_SWIR" and d["source_failed_receipt_sha256"]==prev.OLD_SHA
    assert not d["physical_validation"] and not d["ledger_eligible"]
    return d
def reflectance(a,res,q,offset):
    v=(a!=0)&(a!=65535)
    if res==10:
        assert a.shape==(100,100)
        v=v.reshape(50,2,50,2).all(axis=(1,3));a=a.reshape(50,2,50,2).mean(axis=(1,3))
    assert a.shape==(50,50)
    return (a.astype(float)+offset)/q,v
def diagnostic(arrays,bands,q,offs,fn,tp):
    v=np.ones((50,50),bool);f={}
    for b,a in arrays.items():
        f[b],ok=reflectance(a,bands[b][1],q,offs[b]);v&=ok
    out={}
    for name,m in (("FN",fn),("TP",tp)):
        use=m&v
        out[name]={"n":int(m.sum()),"valid":int(use.sum()),"fields":{k:{"median":float(np.median(a[use])),"p25":float(np.quantile(a[use],.25)),"p75":float(np.quantile(a[use],.75))} if use.any() else None for k,a in f.items()}}
        if "B12" in f:out[name]["B12_lt_0_25"]=int((use&(f["B12"]<.25)).sum())
    return out
def run(group,private,expected):
    http=HTTP();bands=GROUPS[group]
    out={"schema":"geo-obs47-toa-spectral-complement/1","group":group,"source_toa_receipt_sha256":RECEIPT_SHA,"physical_validation":False,"ledger_eligible":False,"full_fallback":False,"assets":{}}
    try:
        d=source();old=prev.prior();c=l.m.source();ps,_=l.catalogue(http)
        assert len(ps)==1 and ps[0]==d["exact_parent"]==old["exact_parent"]
        out.update(status="CATALOGUE_VERIFIED",selection_sha256=sha(canonical(ps)))
        assert out["selection_sha256"]==d["selection_sha256"]
        if private:
            assert expected==out["selection_sha256"]
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            meta=old["candidate_metadata"][0];p=ps[0];root=l.m.xml_root(restored(store,meta["product_xml"]));tile=l.m.xml_root(restored(store,meta["tile_xml"]))
            l2t=l.m.xml_root(restored(store,c["assets"]["tile_xml"]))
            assert l.m.one_text(tile,"TILE_ID")==l.m.one_text(l2t,"L1C_TILE_ID")==l.TILE
            assert l.m.one_text(tile,"SENSING_TIME")==l.m.one_text(l2t,"SENSING_TIME")==l.m.SENSING
            assert l.m.one_text(root,"PRODUCT_URI")==p["Name"] and l.m.one_text(root,"PROCESSING_BASELINE")=="05.11"
            assert all(l.m.origin(tile,res)==l.m.origin(l2t,res) for res in (10,20))
            l.BANDS.update(bands);q,offs=l.radiometry(root)
            assert all(offs[b]==v for b,v in d["radiometry"]["offsets"].items())
            fn,tp=l.m.masks(store,c,l2t);arrays={}
            out.update(exact_parent=p,radiometry={"quantification":q,"offsets":offs})
            l.PREFIX="geo/runs/s2-march-toa-complement-"+group+"-20261220"
            for band in bands:
                a,rec=l.extract(http,client,store,p,root,tile,band);out["assets"][band]=rec
                if a is None:break
                arrays[band]=a
            if len(arrays)==len(bands):
                out.update(status="REAL_NATIVE_TOA_COMPLEMENT",statistics=diagnostic(arrays,bands,q,offs,fn,tp),historical_thresholds_only=True,snw_exact_reconstruction=False,wide_nir_substitutes_narrow=False)
            else:out["status"]="PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_bytes=http.transferred,provider_requests=http.requests)
    assert http.requests<=180 and http.transferred<=MAX_TOTAL_BYTES
    out["sha256_receipt"]=sha(canonical(out));return out
def selftest():
    l.m.selftest()
    a=np.full((50,50),3499,np.uint16);a[0,0]=65535;v=np.ones((50,50),bool)
    d=diagnostic({"B05":a,"B12":a},GROUPS["snow20"],10000,{"B05":-1000,"B12":-1000},v,~v)
    assert d["FN"]["valid"]==2499 and d["FN"]["B12_lt_0_25"]==2499 and d["TP"]["valid"]==0
    b=np.full((100,100),3500,np.uint16);b[0,0]=0
    d=diagnostic({"B08":b},GROUPS["wide10"],10000,{"B08":-1000},v,~v)
    assert d["FN"]["valid"]==2499 and "B12_lt_0_25" not in d["FN"]
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--group",choices=GROUPS,required=False);p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if not a.group or not a.out or (a.private_archive and not a.expected_selection_sha):p.error("group/output and protected selection required")
        d=run(a.group,a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_TOA_COMPLEMENT" if a.private_archive else "CATALOGUE_VERIFIED") else 2)
