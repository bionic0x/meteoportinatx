#!/usr/bin/env python3
"""Frozen blue/red and narrow NIR diagnostic; original L1C B04/B8A only."""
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
NEW={"B04":(3,10),"B8A":(8,20)}
def prior():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(raw)==1789 and sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["march-toa-green-swir.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==RECEIPT_SHA==sha(canonical(d))
    assert d["status"]=="REAL_NATIVE_TOA_GREEN_SWIR" and not d["physical_validation"] and not d["ledger_eligible"]
    assert d["source_failed_receipt_sha256"]==prev.OLD_SHA and set(d["assets"])=={"B03","B11"}
    return d
def reflectance(a,res,q,offset):
    v=(a!=0)&(a!=65535)
    if res==10:
        assert a.shape==(100,100)
        v=v.reshape(50,2,50,2).all(axis=(1,3));a=a.reshape(50,2,50,2).mean(axis=(1,3))
    assert a.shape==(50,50)
    return (a.astype(float)+offset)/q,v
def diagnostic(arrays,q,offs,fn,tp):
    v=np.ones((50,50),bool);f={}
    for b,a in arrays.items():
        f[b],ok=reflectance(a,l.BANDS[b][1],q,offs[b]);v&=ok
    v&=(f["B04"]>0)&(f["B02"]>=0)&(f["B8A"]>=0)
    ratio=np.divide(f["B02"],f["B04"],out=np.full((50,50),np.nan),where=v)
    f["B02_over_B04"]=ratio
    out={}
    for name,m in (("FN",fn),("TP",tp)):
        use=m&v
        out[name]={"n":int(m.sum()),"valid":int(use.sum()),"fields":{k:{"median":float(np.median(a[use])),"p25":float(np.quantile(a[use],.25)),"p75":float(np.quantile(a[use],.75))} if use.any() else None for k,a in f.items()},"blue_red_ge_0_85":int((use&(ratio>=.85)).sum()),"blue_red_ge_0_95":int((use&(ratio>=.95)).sum()),"B8A_ge_0_15":int((use&(f["B8A"]>=.15)).sum()),"B8A_ge_0_35":int((use&(f["B8A"]>=.35)).sum())}
    return out
def run(private,expected):
    http=HTTP();out={"schema":"geo-obs45-toa-red-nir/1","source_toa_receipt_sha256":RECEIPT_SHA,"physical_validation":False,"ledger_eligible":False,"full_fallback":False,"assets":{}}
    try:
        d=prior();old=prev.prior();c=l.m.source();ps,_=l.catalogue(http)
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
            l.BANDS.update(NEW);q,offs=l.radiometry(root)
            assert all(offs[b]==v for b,v in d["radiometry"]["offsets"].items())
            fn,tp=l.m.masks(store,c,l2t);arrays={"B02":prev.replay(store,old["assets"]["B02"])}
            out.update(exact_parent=p,radiometry={"quantification":q,"offsets":offs},reused_blue_window_sha256=old["assets"]["B02"]["window_sha256"])
            l.PREFIX="geo/runs/s2-march-toa-red-nir-20261220"
            for band in NEW:
                a,rec=l.extract(http,client,store,p,root,tile,band);out["assets"][band]=rec
                if a is None:break
                arrays[band]=a
            if len(arrays)==3:
                out.update(status="REAL_NATIVE_RED_NIR_DIAGNOSTIC",statistics=diagnostic(arrays,q,offs,fn,tp),historical_thresholds_only=True,snw_exact_reconstruction=False)
                # Independent quality report corroborates processor identity; it is not GIPP content.
                try:
                    l2p=l.m.xml_root(restored(store,c["assets"]["product_xml"]))
                    paths=[n.text.strip() for n in l2p.iter("IMAGE_FILE") if n.text and n.text.strip().endswith("_B03_10m")]
                    assert len(paths)==1 and paths[0].startswith("GRANULE/")
                    gran=paths[0].split("/IMG_DATA/")[0]
                    prefix=c["parent"]["s3_path"].removeprefix("/eodata/")+"/"+gran+"/QI_DATA/"
                    l.request(http);listing=client.list_objects_v2(Bucket="eodata",Prefix=prefix,MaxKeys=100)
                    assert not listing.get("IsTruncated")
                    matches=[x["Key"] for x in listing.get("Contents",[]) if x["Key"].removeprefix(prefix).lower()=="l2a_quality.xml"]
                    assert len(matches)==1
                    raw,rec=l.small(http,client,store,matches[0],Path(matches[0]).name)
                    rt=l.m.xml_root(raw);versions=sorted({n.get("gippVersion") for n in rt.iter() if n.get("gippVersion")})
                    out["quality_report"]={"archive":rec,"gipp_versions":versions,"gipp_content_verified":False}
                except Exception as e:out["quality_report"]={"status":"UNKNOWN",**safe_error(e)}
            else:out["status"]="PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_bytes=http.transferred,provider_requests=http.requests)
    assert http.requests<=180 and http.transferred<=MAX_TOTAL_BYTES
    out["sha256_receipt"]=sha(canonical(out));return out
def selftest():
    l.m.selftest()
    l.BANDS.update(NEW);a=np.full((100,100),5000,np.uint16);b=np.full((50,50),4500,np.uint16)
    v=np.ones((50,50),bool);n=np.zeros_like(v)
    x=diagnostic({"B02":a,"B04":a,"B8A":b},10000,{k:-1000 for k in ("B02","B04","B8A")},v,n)
    assert x["FN"]["blue_red_ge_0_95"]==2500 and x["FN"]["B8A_ge_0_35"]==2500 and x["TP"]["valid"]==0
    a[0,0]=65535;_,ok=reflectance(a,10,10000,-1000);assert ok.sum()==2499
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if not a.out or (a.private_archive and not a.expected_selection_sha):p.error("output and protected selection required")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_RED_NIR_DIAGNOSTIC" if a.private_archive else "CATALOGUE_VERIFIED") else 2)
