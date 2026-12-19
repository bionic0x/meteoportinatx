#!/usr/bin/env python3
"""Frozen out-of-pilot SNW/SCL morphology tests; source product agreement, not snow truth."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlencode
import uuid

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_native_contrast import xml_root, one_text, array_sha
from geo_obs_s2_quality_masks import full_read
from geo_obs_transport import MAX_ASSET_BYTES, MAX_TOTAL_BYTES

CASES=(
    ("T31TCH_07","S2B","20261207","T31TCH","2026-12-07T10:49:18",(390440,4711060,391440,4712060)),
    ("T31TDG_07","S2B","20261207","T31TDG","2026-12-07T10:49:29",(409300,4688500,410300,4689500)),
    ("T31TDG_15","S2C","20261215","T31TDG","2026-12-15T10:59:22",(409300,4688500,410300,4689500)),
)
PREFIX="geo/runs/s2-morphology-holdout-20261219"

def catalogue(http,case):
    _,sat,day,tile,_,_=case
    filt=f"Collection/Name eq 'SENTINEL-2' and startswith(Name,'{sat}_MSIL2A_{day}T') and contains(Name,'_{tile}_')"
    raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":filt,"$select":"Id,Name,S3Path,Online,ContentDate","$top":20}))
    d=json.loads(raw)
    if d.get("@odata.nextLink") or d.get("@OData.nextLink") or len(d["value"])!=1:
        raise ValueError("ambiguous or unavailable frozen product")
    p=d["value"][0]
    name=p["Name"].removesuffix(".SAFE")
    if not re.fullmatch(rf"{sat}_MSIL2A_{day}T[0-9]{{6}}_N[0-9]{{4}}_R[0-9]{{3}}_{tile}_[0-9]{{8}}T[0-9]{{6}}",name) or p["Online"] is not True:
        raise ValueError("unexpected product identity")
    path=p["S3Path"]
    if not path.startswith("/eodata/Sentinel-2/") or path.split("/")[-1] not in (name,name+".SAFE") or any(x in (".","..","") for x in path.strip("/").split("/")):
        raise ValueError("unsafe SAFE path")
    return {"id":str(uuid.UUID(p["Id"])),"name":name,"s3_path":path,"catalogue_sha256":sha(raw)}

def inventory(client,http,p,case):
    tile=case[3];prefix=p["s3_path"].removeprefix("/eodata/")+"/"
    http.requests+=1
    r=client.list_objects_v2(Bucket="eodata",Prefix=prefix,MaxKeys=200)
    if r.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or r.get("IsTruncated"):
        raise ValueError("incomplete inventory")
    items=r.get("Contents",[])
    if not 0<len(items)<=200:
        raise ValueError("inventory size")
    patterns={"product_xml":r"MTD_MSIL2A\.xml","tile_xml":r"GRANULE/[^/]+/MTD_TL\.xml",
              "SNW":r"GRANULE/[^/]+/QI_DATA/MSK_SNWPRB_20m\.jp2",
              "SCL":rf"GRANULE/[^/]+/IMG_DATA/R20m/{tile}_[0-9]{{8}}T[0-9]{{6}}_SCL_20m\.jp2"}
    out={}
    for role,pat in patterns.items():
        matches=[i for i in items if i["Key"].startswith(prefix) and re.fullmatch(pat,i["Key"][len(prefix):])]
        if len(matches)!=1:
            raise ValueError("missing or ambiguous "+role)
        i=matches[0]
        if type(i["Size"]) is not int or not 0<i["Size"]<=MAX_ASSET_BYTES:
            raise ValueError("asset cap "+role)
        out[role]={"key":i["Key"],"size":i["Size"]}
    if len({v["key"][len(prefix):].split("/")[1] for k,v in out.items() if k!="product_xml"})!=1 or http.transferred+sum(i["size"] for i in out.values())>MAX_TOTAL_BYTES:
        raise ValueError("mixed granule or total cap")
    return out

def validate_xml(prod,tile,p,items,case):
    if one_text(prod,"PRODUCT_URI").removesuffix(".SAFE")!=p["name"] or one_text(prod,"PROCESSING_LEVEL")!="Level-2A":
        raise ValueError("product XML identity")
    sensing=one_text(tile,"SENSING_TIME")
    if not sensing.startswith(case[4]) or case[3] not in one_text(tile,"TILE_ID") or one_text(tile,"HORIZONTAL_CS_CODE")!="EPSG:32631":
        raise ValueError("tile identity/time")
    snw=[(n.text or "").strip() for n in tile.iter() if (n.text or "").strip().endswith("QI_DATA/MSK_SNWPRB_20m.jp2")]
    if len(set(snw))!=1:
        raise ValueError("SNW pointer")
    suffix="GRANULE/"+items["SCL"]["key"].split("/GRANULE/")[1].removesuffix(".jp2")
    scl=[(n.text or "").strip().removesuffix(".jp2") for n in prod.iter("IMAGE_FILE") if (n.text or "").strip().removesuffix(".jp2").endswith(suffix)]
    if len(set(scl))!=1:
        raise ValueError("SCL pointer")
    geos=[g for g in tile.iter("Geoposition") if g.get("resolution")=="20"]
    if len(geos)!=1:
        raise ValueError("native geocoding")
    g=geos[0];origin=tuple(int(one_text(g,k)) for k in ("ULX","ULY","XDIM","YDIM"))
    if origin[2:]!=(20,-20):
        raise ValueError("native orientation")
    return sensing,origin

def read_window(raw,bounds,origin,halo):
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.windows import from_bounds
    l,b,r,t=bounds;pad=20*halo
    with MemoryFile(raw) as f,f.open() as ds:
        if ds.crs is None or ds.crs.to_epsg()!=32631 or ds.count!=1 or (ds.transform.c,ds.transform.f,ds.transform.a,ds.transform.e)!=origin or ds.transform.b or ds.transform.d:
            raise ValueError("native grid differs from XML")
        w=from_bounds(l-pad,b-pad,r+pad,t+pad,ds.transform)
        if any(abs(x-round(x))>1e-6 for x in (w.col_off,w.row_off,w.width,w.height)):
            raise ValueError("misaligned window")
        w=w.round_offsets().round_lengths()
        if w.col_off<0 or w.row_off<0 or w.col_off+w.width>ds.width or w.row_off+w.height>ds.height:
            raise ValueError("outside native coverage")
        a=ds.read(1,window=w);v=ds.read_masks(1,window=w)>0
    if a.shape!=(50+2*halo,50+2*halo) or a.dtype.kind not in "iu":
        raise ValueError("unexpected native support")
    return a,v

def metrics(snw,scl,vs,vc):
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    if snw.shape!=(52,52) or scl.shape!=(50,50) or vs.shape!=snw.shape or vc.shape!=scl.shape:
        raise ValueError("native common support")
    masks=sliding_window_view(vs&(snw>=0)&(snw<=100),(3,3))
    common=masks.all(axis=(-2,-1)) & vc & (scl>=2)&(scl<=11)
    truth=(scl==11)&common
    results={}
    for threshold in (1,50,80,100):
        windows=sliding_window_view(snw>=threshold,(3,3))
        center=windows[:,:,1,1]
        cross=center|windows[:,:,0,1]|windows[:,:,2,1]|windows[:,:,1,0]|windows[:,:,1,2]
        square=windows.any(axis=(-2,-1))
        for name,pred in (("none",center),("cross",cross),("square",square)):
            tp=int((pred&truth).sum());fp=int((pred&~truth&common).sum())
            fn=int((~pred&truth).sum());tn=int((~pred&~truth&common).sum())
            if tp+fp+fn+tn!=int(common.sum()):
                raise ValueError("partition closure")
            results[f"{threshold}_{name}"]={"tp":tp,"fp":fp,"fn":fn,"tn":tn,"iou":tp/(tp+fp+fn) if tp+fp+fn else None}
    return {"core_cells":2500,"common_valid_cells":int(common.sum()),"scl11":int(truth.sum()),
            "excluded_cells":2500-int(common.sum()),"results":results,
            "scl_histogram_common":{str(k):int(((scl==k)&common).sum()) for k in range(2,12)}}

def run(private):
    http=HTTP();r={"schema":"geo-obs-morphology-holdout/1","executed_utc":now(),"status":"UNKNOWN",
                   "frozen_cases":[list(c) for c in CASES],"cases":[],"ledger_eligible":False,
                   "physical_validation":False,"openEO_processing_jobs":0}
    store=client=None
    if private:
        from archive_store import GDriveStore
        store=GDriveStore();client=s3_client("official_default")
        if client is None:raise PermissionError("missing authorized CDSE credentials")
    for case in CASES:
        row={"case":case[0],"status":"UNKNOWN","assets":{}}
        r["cases"].append(row)
        try:
            p=catalogue(http,case);row["parent"]=p;row["status"]="CATALOGUE_ONLY"
            if private:
                items=inventory(client,http,p,case);raw={}
                for role,item in items.items():
                    data=full_read(client,http,item);h=sha(data);path=f"{PREFIX}/{case[0]}/{h}-{item['key'].split('/')[-1]}"
                    store.put(path,data)
                    if store.get(path)!=data:raise ValueError("private readback")
                    raw[role]=data;row["assets"][role]={"sha256":h,"bytes":len(data),"path":path,"readback_verified":True}
                sensing,origin=validate_xml(xml_root(raw["product_xml"]),xml_root(raw["tile_xml"]),p,items,case)
                snw,vs=read_window(raw["SNW"],case[5],origin,1);scl,vc=read_window(raw["SCL"],case[5],origin,0)
                row.update(sensing_time=sensing,window_hashes={"SNW":array_sha(snw),"SCL":array_sha(scl),
                           "SNW_valid":sha(vs.astype("uint8").tobytes()),"SCL_valid":sha(vc.astype("uint8").tobytes())},
                           diagnostic=metrics(snw,scl,vs,vc),status="REAL_NATIVE_HOLDOUT")
        except Exception as exc:
            row.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    expected="REAL_NATIVE_HOLDOUT" if private else "CATALOGUE_ONLY"
    r.update(status=expected if all(x["status"]==expected for x in r["cases"]) else "PARTIAL_OR_BLOCKED",
             http_bytes_received=http.transferred,http_requests=http.requests)
    r["sha256_receipt"]=sha(canonical(r));return r

def self_test():
    import numpy as np
    snw=np.zeros((52,52),dtype="uint8");scl=np.full((50,50),4,dtype="uint8")
    snw[20,20]=100;scl[18:21,18:21]=11
    vs=np.ones(snw.shape,dtype=bool);vc=np.ones(scl.shape,dtype=bool)
    r=metrics(snw,scl,vs,vc)
    assert r["results"]["80_square"]["iou"]==1 and r["results"]["80_none"]["fn"]==8
    vc[19,19]=False;vs[0,0]=False
    r=metrics(snw,scl,vs,vc)
    assert r["excluded_cells"]==2 and r["results"]["80_square"]["tp"]==8
    print("Frozen morphology, common mask, edge and confusion closure PASS")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.out:p.error("--out required")
    r=run(a.private_archive)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(r["status"],[(x["case"],x["status"]) for x in r["cases"]])
    return 0 if r["status"]==("REAL_NATIVE_HOLDOUT" if a.private_archive else "CATALOGUE_ONLY") else 2
if __name__=="__main__":raise SystemExit(main())
