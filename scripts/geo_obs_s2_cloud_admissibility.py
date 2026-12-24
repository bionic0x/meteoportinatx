#!/usr/bin/env python3
"""Cloud-conditioned SNW diagnostic, never a physical snow or ledger admission."""
import argparse
from datetime import date, timedelta
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode
import zipfile
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_morphology_holdout import read_window
from geo_obs_s2_native_contrast import xml_root, one_text, array_sha
from geo_obs_s2_quality_masks import full_read
from geo_obs_transport import MAX_ASSET_BYTES, MAX_TOTAL_BYTES

ARTIFACT=17335940684
ZIP_SHA="6853fa607aa26d94c53db06deb7d0d8bf88db69fe67d9cf37f2c7232311862ab"
RECEIPT_SHA="ff630fa89656d1e1e665ddb406e7ff6b897dfd355d9689380608d11b3a48fc75"
PREFIX="geo/runs/s2-cloud-admissibility-20261220"

def source():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=30).stdout
    if len(raw)!=5324 or sha(raw)!=ZIP_SHA:
        raise ValueError("frozen archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=["historical-baselines.json"] or z.testzip() is not None:
            raise ValueError("frozen archive CRC")
        d=json.loads(z.read("historical-baselines.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or sha(canonical(d))!=h or d["status"]!="REAL_NATIVE_HISTORICAL":
        raise ValueError("frozen receipt identity")
    return d["cases"]

def catalogue(http,rows):
    out=[]
    for row in rows:
        p=row["parent"];parts=p["name"].split("_")
        prefix="_".join(parts[:3])+"_"
        suffix="_"+parts[4]+"_"+parts[5]+"_"
        stamp=parts[2][:8];day=date.fromisoformat(f'{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}');end=day+timedelta(days=1)
        filt=f"Collection/Name eq 'SENTINEL-2' and ContentDate/Start ge {day}T00:00:00.000Z and ContentDate/Start lt {end}T00:00:00.000Z and startswith(Name,'{prefix}') and contains(Name,'{suffix}')"
        raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":filt,"$select":"Id,Name,Online,ContentDate,S3Path","$top":100}))
        d=json.loads(raw)
        if d.get("@odata.nextLink") or d.get("@OData.nextLink") or len(d["value"])>=100:
            raise ValueError("incomplete exact acquisition catalogue")
        candidates=[]
        for x in d["value"]:
            name=x["Name"].removesuffix(".SAFE")
            if not re.fullmatch(re.escape(prefix)+r"N[0-9]{4}"+re.escape(suffix)+r"[0-9]{8}T[0-9]{6}",name):
                raise ValueError("unexpected acquisition identity")
            candidates.append({"id":x["Id"],"name":name,"baseline":name.split("_")[3],"online":x["Online"],"content_date":x["ContentDate"]})
        candidates.sort(key=lambda x:(x["name"],x["id"]))
        out.append({"case":row["case"],"catalogue_sha256":sha(raw),"candidates":candidates,"distinct_baselines":sorted(set(x["baseline"] for x in candidates)),"explicit_same_parent_verified":False})
    return out

def matrix(pred,truth,eligible):
    tp=int((pred&truth&eligible).sum());fp=int((pred&~truth&eligible).sum())
    fn=int((~pred&truth&eligible).sum());tn=int((~pred&~truth&eligible).sum())
    return {"tp":tp,"fp":fp,"fn":fn,"tn":tn,"iou":tp/(tp+fp+fn) if tp+fp+fn else None,"support":tp+fp+fn+tn,"excluded":int(eligible.size-eligible.sum())}

def diagnostic(snw,scl,cld,vs,vc,vd):
    if snw.shape!=(52,52) or cld.shape!=snw.shape or scl.shape!=(50,50) or vs.shape!=snw.shape or vd.shape!=cld.shape or vc.shape!=scl.shape:
        raise ValueError("native support")
    common=sliding_window_view(vs&(snw>=0)&(snw<=100),(3,3)).all(axis=(-2,-1))&vc&(scl>=2)&(scl<=11)
    pred=sliding_window_view(snw>=80,(3,3)).any(axis=(-2,-1));truth=scl==11
    dv=vd&(cld>=0)&(cld<=100);center=cld[1:-1,1:-1];valid=dv[1:-1,1:-1]
    terrestrial=np.isin(scl,[4,5,11])
    result={"raw":matrix(pred,truth,common),"scl_terrestrial":matrix(pred,truth,common&terrestrial),"cld_missing_center":int((common&~valid).sum()),"classes":{},"thresholds":{}}
    for k in range(2,12):
        m=common&(scl==k);v=m&valid
        result["classes"][str(k)]={"cells":int(m.sum()),"cld_valid":int(v.sum()),"cld_ge20":int((v&(center>=20)).sum()),"cld_zero":int((v&(center==0)).sum()),"snw80_square":int((pred&m).sum())}
    for threshold in (10,20,50):
        clear=dv&(cld<threshold)
        halo=sliding_window_view(clear,(3,3)).all(axis=(-2,-1))
        # Central target eligibility plus all-halo CLD validity/threshold. Exclusions remain unknown.
        result["thresholds"][str(threshold)]={"cld_center_only":matrix(pred,truth,common&clear[1:-1,1:-1]),"scl_and_center":matrix(pred,truth,common&terrestrial&clear[1:-1,1:-1]),"scl_and_clear_halo":matrix(pred,truth,common&terrestrial&halo)}
    result["primary"]="scl_and_clear_halo at CLD<20; shadow-only; chosen conservatively, not calibrated"
    if sum(x["cells"] for x in result["classes"].values())!=result["raw"]["support"]:
        raise ValueError("class closure")
    return result

def restore(store,asset):
    raw=store.get(asset["path"])
    if len(raw)!=asset["bytes"] or sha(raw)!=asset["sha256"]:
        raise ValueError("original archive mismatch")
    return raw

def native(http,store,client,row):
    p=row["parent"];raw={k:restore(store,v) for k,v in row["assets"].items()}
    prod=xml_root(raw["product_xml"]);tile=xml_root(raw["tile_xml"])
    if one_text(prod,"PRODUCT_URI").removesuffix(".SAFE")!=p["name"] or one_text(prod,"PROCESSING_BASELINE")!=row["baseline"] or one_text(tile,"SENSING_TIME")!=row["sensing_time"] or one_text(tile,"HORIZONTAL_CS_CODE")!="EPSG:32631":
        raise ValueError("original XML mismatch")
    geos=[g for g in tile.iter("Geoposition") if g.get("resolution")=="20"]
    if len(geos)!=1:raise ValueError("native geocoding")
    origin=tuple(int(one_text(geos[0],k)) for k in ("ULX","ULY","XDIM","YDIM"))
    pointers={(n.text or "").strip() for n in tile.iter() if (n.text or "").strip().endswith("QI_DATA/MSK_CLDPRB_20m.jp2")}
    if len(pointers)!=1:raise ValueError("CLD XML pointer")
    rel=pointers.pop()
    if not re.fullmatch(r"GRANULE/[^/]+/QI_DATA/MSK_CLDPRB_20m\.jp2",rel) or any(x in (".","..") for x in rel.split("/")):raise ValueError("unsafe CLD pointer")
    key=p["s3_path"].removeprefix("/eodata/")+"/"+rel
    http.requests+=1
    h=client.head_object(Bucket="eodata",Key=key);size=h["ContentLength"]
    if h.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or type(size) is not int or not 0<size<=MAX_ASSET_BYTES or http.transferred+size>MAX_TOTAL_BYTES:raise ValueError("CLD cap or metadata")
    cld_raw=full_read(client,http,{"key":key,"size":size})
    dig=sha(cld_raw);path=f"{PREFIX}/{row['case']}/{dig}-MSK_CLDPRB_20m.jp2"
    store.put(path,cld_raw)
    if store.get(path)!=cld_raw:raise ValueError("CLD archive readback")
    bounds=p["case"][5];snw,vs=read_window(raw["SNW"],bounds,origin,1);scl,vc=read_window(raw["SCL"],bounds,origin,0);cld,vd=read_window(cld_raw,bounds,origin,1)
    actual={"SNW":array_sha(snw),"SCL":array_sha(scl),"SNW_valid":sha(vs.astype("uint8").tobytes()),"SCL_valid":sha(vc.astype("uint8").tobytes())}
    if actual!=row["window_hashes"]:raise ValueError("prior window hash mismatch")
    d=diagnostic(snw,scl,cld,vs,vc,vd)
    if any(d["raw"][k]!=row["diagnostic"]["results"]["80_square"][k] for k in ("tp","fp","fn","tn")):raise ValueError("prior matrix mismatch")
    return {"case":row["case"],"status":"REAL_CLD_REPLAY","prior_originals_restored":4,"cld":{"sha256":dig,"bytes":size,"path":path,"readback_verified":True,"window_sha256":array_sha(cld),"mask_sha256":sha(vd.astype("uint8").tobytes())},"diagnostic":d}

def self_test():
    s=np.zeros((52,52),dtype="uint8");c=np.full((50,50),4,dtype="uint8");d=s.copy()
    v=np.ones(s.shape,dtype=bool);w=np.ones(c.shape,dtype=bool)
    s[20,20]=80;c[19,19]=11;d[20,20]=80
    r=diagnostic(s,c,d,v,w,v)
    assert r["raw"]["tp"]==1 and r["thresholds"]["20"]["scl_and_clear_halo"]["excluded"]==9
    assert r["thresholds"]["20"]["scl_and_clear_halo"]["tp"]==0
    c[:]=9;r=diagnostic(s,c,d,v,w,v)
    assert r["scl_terrestrial"]["support"]==0 and r["scl_terrestrial"]["iou"] is None
    d[:]=255;r=diagnostic(s,c,d,v,w,v)
    assert r["cld_missing_center"]==2500
    print("Cloud abstention, missing probability, halo and empty IoU PASS")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.out:p.error("--out required")
    http=HTTP();r={"schema":"geo-obs-14-cloud-admissibility/1","executed_utc":now(),"status":"UNKNOWN","source_receipt_sha256":RECEIPT_SHA,"cases":[],"physical_validation":False,"ledger_eligible":False,"openEO_processing_jobs":0}
    try:
        rows=source();r["catalogue"]=catalogue(http,rows);r["status"]="CATALOGUE_COMPLETE"
        if a.private_archive:
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing CDSE credentials")
            for row in rows:
                try:r["cases"].append(native(http,store,client,row))
                except Exception as exc:r["cases"].append({"case":row["case"],"status":"PARTIAL_OR_BLOCKED",**safe_error(exc)})
            r["status"]="REAL_CLD_REPLAY" if all(x["status"]=="REAL_CLD_REPLAY" for x in r["cases"]) else "PARTIAL_OR_BLOCKED"
    except Exception as exc:r.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    r.update(http_bytes_received=http.transferred,http_requests=http.requests);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(r["status"],[(x["case"],x["status"]) for x in r["cases"]])
    return 0 if r["status"]==("REAL_CLD_REPLAY" if a.private_archive else "CATALOGUE_COMPLETE") else 2
if __name__=="__main__":raise SystemExit(main())
