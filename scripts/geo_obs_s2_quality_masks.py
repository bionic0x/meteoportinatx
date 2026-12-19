#!/usr/bin/env python3
"""Exact Grandvalira native SAFE quality masks. Private evidence, no ledger."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.parse
import uuid

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_native_contrast import (BOUNDS, PRODUCT, PINNED_PARENT_ID, PINNED_GRANULE,
                                        lookup, xml_root, one_text, array_sha)
from geo_obs_transport import S3Asset, MAX_ASSET_BYTES, MAX_TOTAL_BYTES

MASKS = {"SNW": "MSK_SNWPRB_20m.jp2", "CLD": "MSK_CLDPRB_20m.jp2"}
TILE_SHA = "2e5f7c828f4bcabab39c60df945f7a7725b04d634713f04eecaf1dbed35a2cd6"
TILE_BYTES = 626445
TILE_TIME = "2026-12-15T10:59:12.636184Z"
PREFIX = "geo/runs/s2-quality-grandvalira-20261215"
L1C_PREFIX = "S2C_MSIL1C_20261215T105451_"


def l1c_candidates(http):
    filt = ("Collection/Name eq 'SENTINEL-2' and startswith(Name,'"+L1C_PREFIX+
            "') and contains(Name,'_R051_T31TCH_')")
    raw, _ = http.get(CATALOGUE+"/odata/v1/Products?"+urllib.parse.urlencode(
        {"$filter": filt, "$select": "Id,Name,ContentDate,Online", "$top": 20}))
    d = json.loads(raw)
    if d.get("@odata.nextLink") or d.get("@OData.nextLink"):
        raise ValueError("unbounded L1C catalogue response")
    rows = []
    for p in d["value"]:
        if not re.fullmatch(r"S2C_MSIL1C_20261215T105451_N[0-9]{4}_R051_T31TCH_[0-9]{8}T[0-9]{6}(?:\.SAFE)?",p["Name"]):
            raise ValueError("unexpected L1C candidate")
        rows.append({"id": str(uuid.UUID(p["Id"])), "name": p["Name"],
                     "content_date": p["ContentDate"], "online": p["Online"]})
    if len(rows)>20 or len({r["id"] for r in rows})!=len(rows):
        raise ValueError("duplicate or oversized L1C candidates")
    return {"candidates": rows, "response_sha256": sha(raw),
            "explicit_l2a_parent_verified": False, "toa_bands_read": False}


def inventory(client, http, parent):
    if parent["id"] != PINNED_PARENT_ID:
        raise ValueError("wrong SAFE UUID")
    prefix = parent["s3_path"].removeprefix("/eodata/")+"/GRANULE/"+PINNED_GRANULE+"/"
    http.requests += 1
    r = client.list_objects_v2(Bucket="eodata", Prefix=prefix, MaxKeys=200)
    if r.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or r.get("IsTruncated"):
        raise ValueError("incomplete exact granule listing")
    objects = r.get("Contents",[])
    if not 0<len(objects)<=200:
        raise ValueError("unexpected listing")
    roles = {"tile_xml":"MTD_TL.xml", **{k:"QI_DATA/"+v for k,v in MASKS.items()}}
    result = {}
    for k, suffix in roles.items():
        matches = [x for x in objects if x.get("Key")==prefix+suffix]
        if len(matches)!=1:
            raise ValueError("missing/ambiguous expected mask or XML")
        item=matches[0]
        size=item.get("Size")
        if type(size) is not int or not 0<size<=MAX_ASSET_BYTES:
            raise ValueError("asset exceeds existing per-asset cap")
        result[k]={"key":item["Key"],"size":size}
    if result["tile_xml"]["size"]!=TILE_BYTES or http.transferred+sum(x["size"] for x in result.values())>MAX_TOTAL_BYTES:
        raise ValueError("XML identity or total byte cap")
    return result


def full_read(client,http,item):
    a=S3Asset(client,"eodata",item["key"],item["size"],http)
    raw,_=a.get("",limit=min(item["size"],MAX_ASSET_BYTES))
    if len(raw)!=item["size"]:
        raise ValueError("short original")
    return raw


def verify_tile(raw):
    if len(raw)!=TILE_BYTES or sha(raw)!=TILE_SHA:
        raise ValueError("tile XML differs from original contrast")
    root=xml_root(raw)
    if one_text(root,"SENSING_TIME")!=TILE_TIME or "T31TCH" not in one_text(root,"TILE_ID"):
        raise ValueError("wrong tile")
    # Require explicit XML pointer, not just a filename guessed from the PSD.
    for name in MASKS.values():
        hits=[(n.text or "").strip() for n in root.iter()
              if (n.text or "").strip().endswith(name)]
        if len(set(hits))!=1 or not hits[0].endswith("QI_DATA/"+name):
            raise ValueError("mask XML pointer not verified")
    return root


def decode(raw):
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.windows import from_bounds
    with MemoryFile(raw) as f, f.open() as ds:
        if ds.crs is None or ds.crs.to_epsg()!=32631 or ds.count!=1 or tuple(ds.res)!=(20,20):
            raise ValueError("native mask CRS/resolution mismatch")
        if ds.transform.a!=20 or ds.transform.e!=-20 or ds.transform.b or ds.transform.d:
            raise ValueError("native orientation")
        w=from_bounds(*BOUNDS,ds.transform)
        vals=(w.col_off,w.row_off,w.width,w.height)
        if any(abs(x-round(x))>1e-6 for x in vals):
            raise ValueError("unaligned native mask")
        w=w.round_offsets().round_lengths()
        if w.col_off<0 or w.row_off<0 or w.col_off+w.width>ds.width or w.row_off+w.height>ds.height:
            raise ValueError("outside native mask")
        arr=ds.read(1,window=w)
        m=ds.read_masks(1,window=w)>0
        if arr.shape!=(10,10) or not np.issubdtype(arr.dtype,np.integer):
            raise ValueError("mask encoding")
        valid=m & (arr>=0) & (arr<=100)
        # 0 is a possible probability; do not convert to missing merely from value.
        # If the provider/GDAL mask flags it invalid, retain that ambiguity.
        hist={str(int(k)):int((arr==k).sum()) for k in np.unique(arr)}
        return {"shape":[10,10],"native_resolution_m":20,"window":list(vals),
                "dtype":str(arr.dtype),"nodata":None if ds.nodata is None else float(ds.nodata),
                "native_int32_le_sha256":array_sha(arr),
                "valid_uint8_sha256":sha(valid.astype("uint8").tobytes()),
                "valid_cells":int(valid.sum()),"excluded_cells":int((~valid).sum()),
                "raw_histogram":hist,"driver":ds.driver}


def run(private_archive):
    http=HTTP()
    report={"schema":"geo-obs-s2-quality/0.1","executed_utc":now(),"product":PRODUCT,
            "aoi_epsg32631":BOUNDS,"tile_sensing_time":TILE_TIME,
            "ledger_eligible":False,"physical_validation":False,
            "openEO_processing_jobs":0,"status":"UNKNOWN","assets":{}}
    try:
        parent=lookup(http)
        if parent["id"]!=PINNED_PARENT_ID:
            raise ValueError("wrong parent")
        report["parent"]=parent
        report["l1c_catalogue"]=l1c_candidates(http)
        if not private_archive:
            report["status"]="CATALOGUE_ONLY"
        else:
            from archive_store import GDriveStore
            # Verify authorized destination before any authenticated data transfer.
            store=GDriveStore()
            client=s3_client("official_default")
            if client is None:
                raise PermissionError("missing approved CDSE credentials")
            items=inventory(client,http,parent)
            raw=full_read(client,http,items["tile_xml"])
            verify_tile(raw)
            for role,item in items.items():
                if role=="tile_xml":
                    data=raw; diagnostic={"xml_identity_verified":True}
                    name="MTD_TL.xml"
                else:
                    data=full_read(client,http,item)
                    diagnostic=decode(data);name=MASKS[role]
                h=hashlib.sha256(data).hexdigest()
                path=f"{PREFIX}/{h}-{name}"
                store.put(path,data)
                if store.get(path)!=data:
                    raise ValueError("private readback mismatch")
                report["assets"][role]={"key":item["key"],"bytes":len(data),
                    "sha256_full_asset":h,"private_archive_path":path,
                    "private_readback_verified":True,**diagnostic}
            report["status"]="PRIVATE_NATIVE_MASKS_VERIFIED"
    except Exception as exc:
        report.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    report.update(http_bytes_received=http.transferred,http_requests=http.requests)
    report["sha256_receipt"]=sha(canonical(report))
    return report


def self_test():
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    arr=np.arange(100,dtype=np.uint8).reshape(10,10)
    arr[0,0]=255
    arr[0,1]=0
    with MemoryFile() as f:
        with f.open(driver="GTiff",height=10,width=10,count=1,dtype="uint8",
                    crs="EPSG:32631",transform=from_origin(390840,4711660,20,20),
                    nodata=255) as ds:
            ds.write(arr,1)
        r=decode(f.read())
    assert r["valid_cells"]==99 and r["raw_histogram"]["0"]==1
    try:
        verify_tile(b"<r/>")
    except ValueError:
        pass
    else:
        raise AssertionError("altered tile admitted")
    print("Quality grid, zero probability, invalid mask and XML identity tests PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--private-archive",action="store_true")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.out:
        p.error("--out required")
    r=run(a.private_archive)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False)
        f.write("\n")
    print(r["status"])
    return 0 if r["status"]==("PRIVATE_NATIVE_MASKS_VERIFIED" if a.private_archive else "CATALOGUE_ONLY") else 2


if __name__=="__main__":
    raise SystemExit(main())
