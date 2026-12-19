#!/usr/bin/env python3
"""Exact L1C parent of Grandvalira pilot; bounded native JP2 reads, private evidence."""
import argparse
import io
import json
from pathlib import Path
import re
import zipfile

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_native_contrast import BOUNDS, RES, array_sha, asset_for, read_native_window, xml_root, one_text
from geo_obs_s2_quality_masks import full_read, verify_tile, PREFIX as QA_PREFIX, TILE_SHA, TILE_TIME
from geo_obs_transport import MAX_ASSET_BYTES

PID = "c5af6f08-6da0-4f80-bd62-1c3a4bb63265"
NAME = "S2C_MSIL1C_20261215T105451_N0513_R051_T31TCH_20261215T112313"
TILE = "S2C_OPER_MSI_L1C_TL_2CPS_20261215T112313_A011890_T31TCH_N05.13"
PREFIX = "geo/runs/s2-toa-grandvalira-20261215"
BANDS = ("B03", "B11")


def catalogue(http):
    raw, _ = http.get(CATALOGUE+"/odata/v1/Products("+PID+")")
    p=json.loads(raw)
    path=p.get("S3Path")
    if p.get("Id")!=PID or p.get("Name") not in (NAME,NAME+".SAFE") or p.get("Online") is not True:
        raise ValueError("unexpected L1C catalogue identity")
    if not isinstance(path,str) or not path.startswith("/eodata/Sentinel-2/") or path.split("/")[-1] not in (NAME,NAME+".SAFE"):
        raise ValueError("unexpected SAFE path")
    if any(x in ("",".","..") for x in path.strip("/").split("/")):
        raise ValueError("unsafe SAFE path")
    return {"id":PID,"name":p["Name"],"s3_path":path,"catalogue_sha256":sha(raw)}


def inventory(client,http,p):
    prefix=p["s3_path"].removeprefix("/eodata/")+"/"
    http.requests+=1
    r=client.list_objects_v2(Bucket="eodata",Prefix=prefix,MaxKeys=200)
    if r.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or r.get("IsTruncated"):
        raise ValueError("incomplete listing")
    objects=r.get("Contents",[])
    if not 0<len(objects)<=200:
        raise ValueError("inventory cap")
    patterns={"product_xml":r"MTD_MSIL1C\.xml","tile_xml":r"GRANULE/[^/]+/MTD_TL\.xml"}
    patterns.update({b:rf"GRANULE/[^/]+/IMG_DATA/T31TCH_20261215T105451_{b}\.jp2" for b in BANDS})
    out={}
    for role,pattern in patterns.items():
        matches=[i for i in objects if i.get("Key","").startswith(prefix) and re.fullmatch(pattern,i["Key"][len(prefix):])]
        if len(matches)!=1:
            raise ValueError("missing/ambiguous asset "+role)
        i=matches[0]
        if type(i.get("Size")) is not int or i["Size"]<=0:
            raise ValueError("invalid size")
        if role.endswith("_xml") and i["Size"]>2*1024*1024:
            raise ValueError("XML cap")
        out[role]={"key":i["Key"],"size":i["Size"]}
    if len({v["key"][len(prefix):].split("/")[1] for k,v in out.items() if k!="product_xml"})!=1:
        raise ValueError("mixed granules")
    return out


def radiometry(root):
    import math
    q=float(one_text(root,"QUANTIFICATION_VALUE"))
    if not math.isfinite(q) or q<=0 or one_text(root,"PROCESSING_BASELINE")!="05.13":
        raise ValueError("TOA scale/baseline")
    ids={}
    for node in root.iter("Spectral_Information"):
        b=node.get("physicalBand")
        if b in ("B3","B03","B11"):
            k="B03" if b in ("B3","B03") else "B11"
            if k in ids or node.get("bandId") is None:
                raise ValueError("ambiguous band id")
            ids[k]=node.get("bandId")
    if set(ids)!=set(BANDS):
        raise ValueError("missing band ids")
    offsets={}
    for b,bid in ids.items():
        vals=[float(n.text) for n in root.iter("RADIO_ADD_OFFSET") if n.get("band_id")==bid]
        if len(vals)!=1 or not math.isfinite(vals[0]):
            raise ValueError("missing TOA offset")
        offsets[b]=vals[0]
    return {"quantification":q,"offsets":offsets,"band_ids":ids}


def preserve(store,name,raw):
    digest=sha(raw)
    path=f"{PREFIX}/{digest}-{name}"
    store.put(path,raw)
    if store.get(path)!=raw:
        raise ValueError("private archive readback mismatch")
    return {"sha256":digest,"bytes":len(raw),"path":path,"readback_verified":True}


def read_band(client,http,item,role,store):
    import numpy as np
    import rasterio
    # Deliberately use bounded native transport. Never full-read a large JP2.
    a=asset_for(client,http,item)
    def opener(path,mode="rb"):
        if str(path).split("/")[-1]!="native.jp2" or "w" in mode:
            raise FileNotFoundError("no sidecars")
        a.reader.seek(0)
        return a.reader
    try:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_PAM_ENABLED="NO",GDAL_NUM_THREADS="1"):
            with rasterio.open("native.jp2",opener=opener) as ds:
                arr,meta=read_native_window(ds,role)
                from rasterio.windows import Window
                mask=ds.read_masks(1,window=Window(*meta["window"]))>0
                valid=mask&(arr!=0)&(arr!=65535)
                if valid.shape!=arr.shape:
                    raise ValueError("validity grid")
        data=np.asarray(arr,dtype="<i4",order="C")
        validity=valid.astype("uint8")
        evidence=a.transfer_evidence({"pilot_native_int32_le":array_sha(data)})
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("dn.i32le",data.tobytes())
            z.writestr("valid.u8",validity.tobytes())
            if a.full_hash is not None:
                z.writestr("source.jp2",a.reader.getvalue())
            else:
                for offset,raw in sorted(a.reader.blocks.items()):
                    z.writestr(f"ranges/{offset}.bin",raw)
            z.writestr("receipt.json",canonical({"asset":item,"transfer":evidence,"window":meta,
                "valid_sha256":sha(validity.tobytes())}))
        archived=preserve(store,role+"-native-window.zip",payload.getvalue())
        return {"status":"WINDOW_READ","asset":item,"window":meta,"transfer":evidence,
                "valid_sha256":sha(validity.tobytes()),"valid_cells":int(valid.sum()),"archive":archived}
    except Exception as exc:
        # Keep successful byte ranges even if decoder refuses the bounded read.
        evidence=a.transfer_evidence()
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,"w",compression=zipfile.ZIP_DEFLATED) as z:
            if a.full_hash is not None:
                z.writestr("source.jp2",a.reader.getvalue())
            else:
                for offset,raw in sorted(a.reader.blocks.items()):
                    z.writestr(f"ranges/{offset}.bin",raw)
            z.writestr("receipt.json",canonical({"asset":item,"transfer":evidence,"decoded":False}))
        return {"status":"WINDOW_BLOCKED","asset":item,"transfer":evidence,
                "archive":preserve(store,role+"-partial-ranges.zip",payload.getvalue()),**safe_error(exc)}


def run(private):
    http=HTTP()
    report={"schema":"geo-obs-native-toa/1","executed_utc":now(),"status":"UNKNOWN",
            "ledger_eligible":False,"physical_validation":False,"openEO_processing_jobs":0,
            "aoi_epsg32631":BOUNDS,"assets":{}}
    try:
        p=catalogue(http);report["catalogue"]=p
        report["status"]="CATALOGUE_ONLY"
        if private:
            from archive_store import GDriveStore
            store=GDriveStore()
            source=verify_tile(store.get(f"{QA_PREFIX}/{TILE_SHA}-MTD_TL.xml"))
            if one_text(source,"L1C_TILE_ID")!=TILE:
                raise ValueError("L2A source tile mismatch")
            c=s3_client("official_default")
            if c is None:
                raise PermissionError("missing CDSE credentials")
            items=inventory(c,http,p);report["inventory"]=items
            report["stage"]="L1C_XML"
            raw=full_read(c,http,items["product_xml"])
            root=xml_root(raw);meta=radiometry(root)
            for b in BANDS:
                suffix=items[b]["key"].split("/GRANULE/")[1].removesuffix(".jp2")
                hits=[(n.text or "").strip() for n in root.iter("IMAGE_FILE") if (n.text or "").strip().removesuffix(".jp2").endswith("GRANULE/"+suffix)]
                if len(set(hits))!=1:
                    raise ValueError("missing product XML band pointer")
            report["radiometry"]=meta
            report["assets"]["product_xml"]=preserve(store,"MTD_MSIL1C.xml",raw)
            raw=full_read(c,http,items["tile_xml"]);tile=xml_root(raw)
            if one_text(tile,"TILE_ID")!=TILE or one_text(tile,"SENSING_TIME")!=TILE_TIME or one_text(tile,"HORIZONTAL_CS_CODE")!="EPSG:32631":
                raise ValueError("L1C tile identity/time/CRS mismatch")
            report["assets"]["tile_xml"]=preserve(store,"L1C-MTD_TL.xml",raw)
            report["source_tile_verified"]=True
            for b in BANDS:
                report["stage"]=b
                report["assets"][b]=read_band(c,http,items[b],b,store)
            report["status"]="NATIVE_TOA_WINDOWS_VERIFIED" if all(report["assets"][b]["status"]=="WINDOW_READ" for b in BANDS) else "PARTIAL_BOUNDED_READ"
    except Exception as exc:
        report.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    report.update(http_bytes_received=http.transferred,http_requests=http.requests)
    report["sha256_receipt"]=sha(canonical(report))
    return report


def self_test():
    xml=b'<r><QUANTIFICATION_VALUE>10000</QUANTIFICATION_VALUE><PROCESSING_BASELINE>05.13</PROCESSING_BASELINE><Spectral_Information physicalBand="B3" bandId="2"/><Spectral_Information physicalBand="B11" bandId="11"/><RADIO_ADD_OFFSET band_id="2">-1000</RADIO_ADD_OFFSET><RADIO_ADD_OFFSET band_id="11">-1000</RADIO_ADD_OFFSET></r>'
    assert radiometry(xml_root(xml))["offsets"]=={"B03":-1000,"B11":-1000}
    try:
        radiometry(xml_root(xml.replace(b"RADIO_ADD_OFFSET",b"BOA_ADD_OFFSET")))
    except ValueError:
        pass
    else:
        raise AssertionError("BOA offsets accepted as TOA")
    assert RES["B03"]==10 and RES["B11"]==20
    print("Native TOA quantification, offsets and resolution contract PASS")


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
    print(r["status"],r.get("stage"))
    return 0 if r["status"]==("NATIVE_TOA_WINDOWS_VERIFIED" if a.private_archive else "CATALOGUE_ONLY") else 2


if __name__=="__main__":
    raise SystemExit(main())
