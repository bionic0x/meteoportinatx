#!/usr/bin/env python3
"""Exact native SAFE/COG anchor, bounded reads only. No raw public data or fallback."""
import argparse, io, json, os, re, subprocess, zipfile
from pathlib import Path
from urllib.parse import urlencode
import numpy as np
from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, sha, safe_error, s3_client
from geo_obs_s2_native_contrast import xml_root, one_text, radiometry
from geo_obs_s2_quality_masks import full_read
from geo_obs_transport import S3Asset, Asset, MAX_ASSET_BYTES

PRODUCTS=("S2A_MSIL2A_20210102T104441_N0214_R008_T31TDG_20210102T132923",
          "S2A_MSIL2A_20210102T104441_N0500_R008_T31TDG_20230403T191215")
ART=17337243200
ZIP_SHA="db09b68a6b851b1dc9135a373dcace7c51bb4085c569278325b0d2eb86564d15"
RECEIPT_SHA="f4065429d4e8b2f16ec43c8e743ea420d6012803c34815c434f6d43d71cfe58b"
BOUNDS=(409300,4688500,410300,4689500)
ORIGIN=(399960,4700040)
ROLES={"green":("B03",10),"swir16":("B11",20),"scl":("SCL",20)}
PREFIX="geo/runs/s2-native-offset-anchor-20261220"

def prior():
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],check=True,stdout=subprocess.PIPE,timeout=30).stdout
    if len(b)!=7179 or sha(b)!=ZIP_SHA:raise ValueError("pinned COG archive")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.namelist()!=["paired-cog.json"] or z.testzip() is not None:raise ValueError("COG CRC")
        d=json.loads(z.read("paired-cog.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or sha(canonical(d))!=h or d["status"]!="REAL_COG_WINDOWS":raise ValueError("COG receipt")
    if tuple(x["product"] for x in d["cases"])!=PRODUCTS:raise ValueError("COG identity")
    return d["cases"]

def catalogue(http,product):
    raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":f"Collection/Name eq 'SENTINEL-2' and (Name eq '{product}' or Name eq '{product}.SAFE')","$select":"Id,Name,S3Path,Online","$top":2}))
    d=json.loads(raw);rows=d["value"]
    if d.get("@odata.nextLink") or d.get("@OData.nextLink") or len(rows)>1:raise ValueError("ambiguous exact product")
    if not rows:return None,raw
    p=rows[0];path=p["S3Path"]
    if p["Name"].removesuffix(".SAFE")!=product or not path.startswith("/eodata/Sentinel-2/") or path.split("/")[-1].removesuffix(".SAFE")!=product or any(x in (".","..","") for x in path.strip("/").split("/")):raise ValueError("catalogue identity")
    return p,raw

def inventory(client,http,p):
    prefix=p["S3Path"].removeprefix("/eodata/")+"/"
    http.requests+=1
    if http.requests>180:raise ValueError("request cap")
    r=client.list_objects_v2(Bucket="eodata",Prefix=prefix,MaxKeys=200)
    if r.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or r.get("IsTruncated"):raise ValueError("incomplete exact listing")
    patterns={"product_xml":r"MTD_MSIL2A\.xml","tile_xml":r"GRANULE/[^/]+/MTD_TL\.xml"}
    for role,(band,res) in ROLES.items():
        patterns[role]=rf"GRANULE/[^/]+/IMG_DATA/R{res}m/T31TDG_20210102T104441_{band}_{res}m\.jp2"
    out={}
    for role,pat in patterns.items():
        hits=[x for x in r.get("Contents",[]) if x["Key"].startswith(prefix) and re.fullmatch(pat,x["Key"][len(prefix):])]
        if len(hits)!=1 or not 0<hits[0]["Size"]:raise ValueError("missing exact role "+role)
        out[role]={"key":hits[0]["Key"],"size":hits[0]["Size"]}
    if len({v["key"][len(prefix):].split("/")[1] for k,v in out.items() if k!="product_xml"})!=1:raise ValueError("mixed granule")
    return out

def save(store,case,name,raw):
    h=sha(raw);path=f"{PREFIX}/{case}/{h}-{name}"
    store.put(path,raw)
    if store.get(path)!=raw:raise ValueError("private readback")
    return {"path":path,"bytes":len(raw),"sha256":h,"readback_verified":True}

def xml_metadata(prod,tile,items,old):
    if one_text(prod,"PRODUCT_URI").removesuffix(".SAFE")!=old["product"]:raise ValueError("product XML identity")
    if one_text(tile,"TILE_ID")!=old["xml"]["tile"] or one_text(tile,"L1C_TILE_ID")!=old["xml"]["l1c_tile"] or one_text(tile,"SENSING_TIME")!=old["xml"]["sensing_time"] or one_text(tile,"HORIZONTAL_CS_CODE")!="EPSG:32631":raise ValueError("tile XML identity")
    for role in ROLES:
        suffix="GRANULE/"+items[role]["key"].split("/GRANULE/")[1].removesuffix(".jp2")
        if len([n for n in prod.iter("IMAGE_FILE") if (n.text or "").strip().removesuffix(".jp2")==suffix])!=1:raise ValueError("missing exact XML band pointer")
    if old["product"]==PRODUCTS[1]:
        m=radiometry(prod)
        if m["processing_baseline"]!="05.00":raise ValueError("native baseline")
    else:
        if one_text(prod,"PROCESSING_BASELINE")!="02.14":raise ValueError("legacy baseline")
        if list(prod.iter("BOA_ADD_OFFSET")):m=radiometry(prod)
        else:m={"processing_baseline":"02.14","boa_quantification_value":float(one_text(prod,"BOA_QUANTIFICATION_VALUE")),"boa_add_offset":{"B03":0,"B11":0},"legacy_offset_absent":True}
    if m["boa_quantification_value"]!=10000:raise ValueError("unexpected quantification")
    for _,(band,res) in ROLES.items():
        g=[x for x in tile.iter("Geoposition") if x.get("resolution")==str(res)]
        if len(g)!=1 or tuple(int(one_text(g[0],k)) for k in ("ULX","ULY","XDIM","YDIM"))!=(*ORIGIN,res,-res):raise ValueError("XML grid")
    return m

def hashes(arr,role,meta):
    band,_=ROLES[role];dtype="<u1" if role=="scl" else "<u2"
    a=arr.astype("int64");limit=255 if role=="scl" else 65535
    if np.any((a<0)|(a>limit)):raise ValueError("native integer domain")
    out={"native_dn":sha(a.astype(dtype).tobytes())}
    if role=="scl":return out
    valid=(a!=0)&(a!=65535)
    x=a+meta["boa_add_offset"][band]
    if not np.all(x[valid]==np.rint(x[valid])):raise ValueError("noninteger offset")
    for name,y in (("native_offset_unclipped",x),("native_offset_clip0",np.maximum(x,0)),("native_offset_clip1",np.maximum(x,1))):
        y=np.where(valid,y,a)
        if np.all((y>=0)&(y<=65535)):out[name]=sha(y.astype(dtype).tobytes())
    return out

def native_window(asset,role):
    import rasterio
    from rasterio.windows import from_bounds
    _,res=ROLES[role]
    def opener(path,mode="rb"):
        if str(path).split("/")[-1]!="native.jp2" or "w" in mode:raise FileNotFoundError("no sidecar")
        asset.reader.seek(0)
        return asset.reader
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_PAM_ENABLED="NO",GDAL_NUM_THREADS="1"):
        with rasterio.open("native.jp2",opener=opener) as ds:
            if ds.crs is None or ds.crs.to_epsg()!=32631 or ds.count!=1 or tuple(ds.res)!=(res,res) or (ds.transform.c,ds.transform.f)!=ORIGIN or ds.transform.b or ds.transform.d:raise ValueError("native grid")
            w=from_bounds(*BOUNDS,ds.transform)
            if any(abs(x-round(x))>1e-6 for x in (w.col_off,w.row_off,w.width,w.height)):raise ValueError("unaligned native window")
            w=w.round_offsets().round_lengths()
            if w.col_off<0 or w.row_off<0 or w.col_off+w.width>ds.width or w.row_off+w.height>ds.height:raise ValueError("outside native coverage")
            a=ds.read(1,window=w)
    if a.shape!=(1000//res,1000//res) or a.dtype.kind not in "iu":raise ValueError("native array")
    return a

def archive_ranges(store,case,role,asset):
    # Preserve exact downloaded bytes, not a purported complete JP2.
    if asset.mode=="BOUNDED_FULL_ASSET":
        return save(store,case,role+".jp2",asset.reader.getvalue())
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_STORED) as z:
        for off,raw in sorted(asset.reader.blocks.items()):
            z.writestr(f"{off:012d}.bin",raw)
        z.writestr("ranges.json",canonical(asset.reader.evidence))
    return save(store,case,role+"-range-originals.zip",f.getvalue())

def run(private,expected=None):
    http=HTTP();out={"schema":"geo-obs-22-native-offset-anchor/1","status":"UNKNOWN","cases":[],"physical_validation":False,"ledger_eligible":False,"source_cog_receipt_sha256":RECEIPT_SHA,"full_fallback":False}
    try:
        olds=prior();selections=[];raws=[]
        for product in PRODUCTS:
            p,raw=catalogue(http,product);selections.append(p);raws.append(raw)
        out["selection_sha256"]=sha(canonical(selections))
        if expected and out["selection_sha256"]!=expected:raise ValueError("catalogue selection changed")
        if selections[1] is None or selections[1]["Online"] is not True:raise ValueError("PB0500 unavailable")
        if private:
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise ValueError("missing approved S3 credentials")
        for p,raw,old in zip(selections,raws,olds):
            case=old["product"].split("_")[3];row={"case":case,"product":old["product"],"parent":p,"catalogue_sha256":sha(raw),"status":"CATALOGUE_ONLY" if p and p["Online"] else "EXACT_PRODUCT_UNAVAILABLE","assets":{}}
            out["cases"].append(row)
            if not private:continue
            row["catalogue_archive"]=save(store,case,"catalogue.json",raw)
            if not p or not p["Online"]:continue
            try:
                items=inventory(client,http,p);row["inventory"]=items
                prod=full_read(client,http,items["product_xml"]);tile=full_read(client,http,items["tile_xml"])
                row["assets"]["product_xml"]=save(store,case,"MTD_MSIL2A.xml",prod)
                row["assets"]["tile_xml"]=save(store,case,"MTD_TL.xml",tile)
                row["cog_xml_byte_identical"]=sha(tile)==old["xml"]["sha256"]
                m=xml_metadata(xml_root(prod),xml_root(tile),items,old);row["radiometry"]=m
                for role in ROLES:
                    a=None;rr={"status":"UNKNOWN"};row["assets"][role]=rr
                    try:
                        item=items[role];backend=S3Asset(client,"eodata",item["key"],item["size"],http)
                        a=Asset(backend,"",None,item["size"],"cdse_s3")
                        arr=native_window(a,role);h=hashes(arr,role,m)
                        target=old["windows"][role]["window_sha256"]
                        rr.update(status="WINDOW_READ",candidate_hashes=h,cog_target_sha256=target,exact_matches=[k for k,v in h.items() if v==target])
                    except Exception as e:rr.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
                    if a is not None:
                        rr["transfer"]=a.transfer_evidence()
                        rr["private_originals"]=archive_ranges(store,case,role,a)
                row["status"]="REAL_NATIVE_WINDOW_CONTRAST" if all(row["assets"][k]["status"]=="WINDOW_READ" for k in ROLES) else "PARTIAL_OR_BLOCKED"
                if row["status"]=="REAL_NATIVE_WINDOW_CONTRAST":
                    sets=[set(row["assets"][k]["exact_matches"]) for k in ("green","swir16")]
                    same_scl=row["assets"]["scl"]["exact_matches"]==["native_dn"]
                    if same_scl and all(x and "native_dn" not in x for x in sets) and sets[0]&sets[1]:row["window_encoding"]="OFFSET_ALREADY_APPLIED"
                    elif same_scl and all(x=={"native_dn"} for x in sets):row["window_encoding"]="NATIVE_DN"
                    else:row["window_encoding"]="UNKNOWN"
            except Exception as e:row.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
        out["status"]="CATALOGUE_VERIFIED" if not private else "REAL_NATIVE_WINDOW_CONTRAST" if out["cases"][1]["status"]=="REAL_NATIVE_WINDOW_CONTRAST" else "PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(http_bytes_received=http.transferred,http_requests=http.requests)
    out["sha256_receipt"]=sha(canonical(out));return out

def selftest():
    a=np.array([[0,500,1500,65535]],dtype="uint16")
    m={"boa_add_offset":{"B03":-1000}}
    h=hashes(a,"green",m)
    assert h["native_dn"]==sha(a.astype("<u2").tobytes()) and "native_offset_unclipped" not in h
    assert h["native_offset_clip0"]==sha(np.array([[0,0,500,65535]],dtype="<u2").tobytes())
    assert h["native_offset_clip1"]==sha(np.array([[0,1,500,65535]],dtype="<u2").tobytes())
    print("Native DN, offset hypotheses, invalid special codes PASS")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if a.private_archive and not a.expected_selection_sha:p.error("private run requires selection")
        d=run(a.private_archive,a.expected_selection_sha);a.out.write_bytes(canonical(d));print(d["status"],d["http_requests"],d["http_bytes_received"])
        raise SystemExit(0 if d["status"] in ("CATALOGUE_VERIFIED","REAL_NATIVE_WINDOW_CONTRAST") else 2)
