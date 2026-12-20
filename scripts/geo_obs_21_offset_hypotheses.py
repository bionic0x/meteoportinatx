#!/usr/bin/env python3
"""Replay exact paired COGs; quantify both offset hypotheses, not resolve without JP2."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import numpy as np
import geo_obs_17_paired_cog as pair

ART=17337243200
ZIP_SHA="db09b68a6b851b1dc9135a373dcace7c51bb4085c569278325b0d2eb86564d15"
RECEIPT_SHA="f4065429d4e8b2f16ec43c8e743ea420d6012803c34815c434f6d43d71cfe58b"
def frozen():
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    if len(b)!=7179 or pair.sha(b)!=ZIP_SHA:raise ValueError("paired ZIP identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.namelist()!=["paired-cog.json"] or z.testzip() is not None:raise ValueError("paired CRC")
        d=json.loads(z.read("paired-cog.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or h!=pair.sha(pair.canonical(d)) or d["status"]!="REAL_COG_WINDOWS":raise ValueError("paired canonical receipt")
    return d
def reflect(a,offset):
    g=a["green"].astype("float64");s=a["swir16"].astype("float64")
    if g.shape!=(100,100) or s.shape!=(50,50) or a["scl"].shape!=s.shape:raise ValueError("grid shape")
    # All four native 10m cells must be valid; no interpolation or partial fill.
    vg=((g!=0)&(g!=65535)).reshape(50,2,50,2).all(axis=(1,3))
    valid=vg&(s!=0)&(s!=65535)
    g=g.reshape(50,2,50,2).mean(axis=(1,3))*.0001+offset
    s=s*.0001+offset
    nd=np.full(s.shape,np.nan)
    denom=g+s; support=valid&(g>=0)&(s>=0)&(denom>1e-8)
    np.divide(g-s,denom,out=nd,where=support)
    return g,s,nd,valid,support
def stats(x):
    return {"n":int(x.size),"mean":float(x.mean()) if x.size else None,"median":float(np.median(x)) if x.size else None,
            "rmse":float(np.sqrt(np.mean(x*x))) if x.size else None}
def run():
    r={"schema":"geo-obs-21-offset-hypotheses/1","status":"UNKNOWN","source_receipt_sha256":RECEIPT_SHA,
       "physical_validation":False,"ledger_eligible":False,"reflectance_resolved":False,"native_jp2_comparison":False}
    b=pair.Budget()
    try:
        prior=frozen();rows=pair.source();arrays=[];meta=[]
        for i,f in enumerate(rows):
            p=f["properties"];old=prior["cases"][i]
            xml=pair.xml(pair.Asset(f["assets"]["granule_metadata"]["href"],b),i)
            if xml!=old["xml"]:raise ValueError("XML readback differs")
            a={};w={}
            for role in ("scl","green","swir16"):
                a[role],w[role]=pair.window(pair.Asset(f["assets"][role]["href"],b),f["assets"][role],role)
            if w!=old["windows"]:raise ValueError("COG readback differs")
            bands=[f["assets"][k]["raster:bands"][0] for k in ("green","swir16")]
            if any(x["scale"]!=.0001 or x["nodata"]!=0 or x["offset"]!=(-.1 if i else 0) for x in bands):raise ValueError("frozen raster metadata")
            if p["earthsearch:boa_offset_applied"]!=bool(i):raise ValueError("offset flag changed")
            meta.append({"product":old["product"],"l1c_tile":xml["l1c_tile"],"boa_offset_applied":p["earthsearch:boa_offset_applied"],
                         "stac_offset":bands[0]["offset"],"xml_sha256":xml["sha256"]})
            arrays.append(a)
        r["identity"]={"cases":meta,"all_prior_xml_and_window_hashes_reproduced":True,
            "same_l1c_processing_identity":meta[0]["l1c_tile"]==meta[1]["l1c_tile"],
            "scope":"same acquisition; L1C processing differs, not a pure L2A intervention"}
        g0,s0,n0,v0,q0=reflect(arrays[0],0)
        g1,s1,n1,v1,q1=reflect(arrays[1],0)
        g2,s2,n2,v2,q2=reflect(arrays[1],-.1)
        support=q0&q1&q2
        land=support&np.isin(arrays[0]["scl"],[4,5,11])&np.isin(arrays[1]["scl"],[4,5,11])
        r["support"]={"total":2500,"raw_common":int((v0&v1&v2).sum()),"all_hypotheses":int(support.sum()),
            "both_scl_terrestrial":int(land.sum()),"unknown_physical":2500-int(land.sum())}
        r["hypotheses"]={}
        for name,g,s,n,v in (("flag_implies_no_second_offset",g1,s1,n1,v1),("stac_declared_offset_minus_0p1",g2,s2,n2,v2)):
            r["hypotheses"][name]={"negative_green":int((v&(g<0)).sum()),"negative_swir":int((v&(s<0)).sum()),
                "delta_green_common":stats((g-g0)[support]),"delta_swir_common":stats((s-s0)[support]),
                "delta_ndsi_common":stats((n-n0)[support]),
                "ndsi_ge_0p4_common":int((support&(n>=.4)).sum()),
                "ndsi_ge_0p4_both_terrestrial":int((land&(n>=.4)).sum())}
        r["legacy_ndsi_ge_0p4_common"]=int((support&(n0>=.4)).sum())
        r["hypothesis_threshold_flips"]=int((support&((n1>=.4)!=(n2>=.4))).sum())
        r["status"]="REAL_OFFSET_SENSITIVITY"
    except Exception as e:r.update(status="PARTIAL_OR_BLOCKED",error=type(e).__name__+": "+str(e)[:250])
    r.update(provider_bytes=b.transferred,provider_requests=b.requests)
    r["sha256_receipt"]=pair.sha(pair.canonical(r))
    return r
def selftest():
    a={"green":np.full((100,100),2000),"swir16":np.full((50,50),1000),"scl":np.full((50,50),11)}
    g,s,n,v,q=reflect(a,0);assert np.allclose(n,1/3)
    g,s,n,v,q=reflect(a,-.1);assert np.allclose(n,1)
    a["green"][0,0]=0;assert not reflect(a,0)[3][0,0]
    print("Offset, 2x2 support, invalid propagation PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        d=run();a.out.write_bytes(pair.canonical(d));print(d["status"],d.get("error",""))
        raise SystemExit(0 if d["status"]=="REAL_OFFSET_SENSITIVITY" else 2)
