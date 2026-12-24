#!/usr/bin/env python3
"""First fixed seasonal native CLD/SNW/SCL tranche. Research only; no physical truth."""
import argparse
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode
import uuid
import zipfile

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_morphology_holdout import inventory, validate_xml, read_window
from geo_obs_s2_native_contrast import xml_root, one_text, array_sha
from geo_obs_s2_quality_masks import full_read
from geo_obs_s2_cloud_admissibility import diagnostic, self_test
from geo_obs_transport import MAX_ASSET_BYTES, MAX_TOTAL_BYTES

ARTIFACT=17337351422
ZIP_SHA="fa98711803e34a9dc6a002aabda7594a793002b18a57937a99a812975760d756"
RECEIPT_SHA="c6064f49eec8e864461846b441494150be87aa593ccc1783b12c62c5ef9cbad9"
BOUNDS={"T31TDG":(409300,4688500,410300,4689500),"T31TCH":(390440,4711060,391440,4712060)}
# Alternate sites by quarter, fixed without looking at any masks. Remaining four rows retained.
BATCH=(("T31TDG","01"),("T31TCH","04"),("T31TDG","07"),("T31TCH","10"))
PREFIX="geo/runs/s2-seasonal-native-20261220-a"

def roster():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    if len(raw)!=140655 or sha(raw)!=ZIP_SHA:raise ValueError("frozen catalogue ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=32 or len(set(z.namelist()))!=32:raise ValueError("frozen catalogue CRC")
        d=json.loads(z.read("catalogue-receipt.json"))
        for part in d["exact"]+d["seasonal"]:
            for page in part["pages"]:
                b=z.read(page["file"])
                if len(b)!=page["bytes"] or sha(b)!=page["sha256"]:raise ValueError("page identity")
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or sha(canonical(d))!=h or d["status"]!="CATALOGUE_COMPLETE":raise ValueError("frozen catalogue receipt identity")
    out={}
    for x in d["seasonal"]:
        tile=x["tile"];month=x["window"][0][5:7];name=x["selection"]
        if tile not in BOUNDS or month not in ("01","04","07","10") or not re.fullmatch(rf"S2[ABC]_MSIL2A_2025{month}[0-9]{{2}}T[0-9]{{6}}_N0511_R[0-9]{{3}}_{tile}_[0-9]{{8}}T[0-9]{{6}}",name or ""):
            raise ValueError("unexpected frozen roster")
        if (tile,month) in out:raise ValueError("duplicate stratum")
        out[tile,month]=name
    if len(out)!=8 or len(set(out.values()))!=8:raise ValueError("incomplete seasonal roster")
    return out

def exact(http,name,tile,month):
    filt=f"Collection/Name eq 'SENTINEL-2' and (Name eq '{name}.SAFE' or Name eq '{name}')"
    raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":filt,"$select":"Id,Name,S3Path,Online,ContentDate","$top":20}))
    d=json.loads(raw)
    if d.get("@odata.nextLink") or d.get("@OData.nextLink") or len(d["value"])!=1:raise ValueError("exact SAFE unavailable or ambiguous")
    p=d["value"][0]
    path=p["S3Path"]
    if p["Name"].removesuffix(".SAFE")!=name or p["Online"] is not True or not path.startswith("/eodata/Sentinel-2/") or path.split("/")[-1] not in (name,name+".SAFE") or any(x in (".","..","") for x in path.strip("/").split("/")):raise ValueError("exact SAFE identity")
    day=name.split("_")[2][:8];iso=f"{day[:4]}-{day[4:6]}-{day[6:8]}"
    return {"id":str(uuid.UUID(p["Id"])),"name":name,"s3_path":path,"case":[tile+"_"+month,name[:3],day,tile,iso+"T",BOUNDS[tile]],"catalogue_sha256":sha(raw)}

def pointer(root,name):
    hits={(n.text or "").strip() for n in root.iter() if (n.text or "").strip().endswith("QI_DATA/"+name)}
    if len(hits)!=1:raise ValueError("unique XML mask pointer required")
    rel=hits.pop()
    if not re.fullmatch(r"GRANULE/[^/]+/QI_DATA/"+re.escape(name),rel) or any(x in ("","..",".") for x in rel.split("/")):raise ValueError("unsafe mask pointer")
    return rel

def native(http,store,client,p,row):
    case=p["case"];items=inventory(client,http,p,case);raw={}
    for role in ("product_xml","tile_xml"):
        raw[role]=full_read(client,http,items[role])
    prod=xml_root(raw["product_xml"]);tile=xml_root(raw["tile_xml"])
    sensing,origin=validate_xml(prod,tile,p,items,case)
    if one_text(prod,"PROCESSING_BASELINE")!="05.11" or "N05.11" not in one_text(tile,"TILE_ID"):raise ValueError("processing baseline differs")
    prefix=p["s3_path"].removeprefix("/eodata/")+"/"
    if prefix+pointer(tile,"MSK_SNWPRB_20m.jp2")!=items["SNW"]["key"]:raise ValueError("SNW pointer mismatch")
    cld=prefix+pointer(tile,"MSK_CLDPRB_20m.jp2")
    if cld.rsplit("/",2)[0]!=items["SNW"]["key"].rsplit("/",2)[0]:raise ValueError("mixed granules")
    http.requests+=1
    h=client.head_object(Bucket="eodata",Key=cld);size=h["ContentLength"]
    if h.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or type(size) is not int or not 0<size<=MAX_ASSET_BYTES or http.transferred+size+items["SNW"]["size"]+items["SCL"]["size"]>MAX_TOTAL_BYTES:raise ValueError("CLD or aggregate cap")
    items["CLD"]={"key":cld,"size":size}
    for role in ("SNW","SCL","CLD"):
        raw[role]=full_read(client,http,items[role])
    for role,b in raw.items():
        h=sha(b);path=f"{PREFIX}/{case[0]}/{h}-{items[role]['key'].split('/')[-1]}"
        store.put(path,b)
        if store.get(path)!=b:raise ValueError("private readback")
        row["assets"][role]={"sha256":h,"bytes":len(b),"path":path,"readback_verified":True}
    snw,vs=read_window(raw["SNW"],case[5],origin,1);scl,vc=read_window(raw["SCL"],case[5],origin,0);cld,vd=read_window(raw["CLD"],case[5],origin,1)
    row.update(status="REAL_NATIVE_SEASONAL",sensing_time=sensing,baseline="05.11",diagnostic=diagnostic(snw,scl,cld,vs,vc,vd),
        window_hashes={"SNW":array_sha(snw),"SCL":array_sha(scl),"CLD":array_sha(cld),"SNW_valid":sha(vs.astype("uint8").tobytes()),"SCL_valid":sha(vc.astype("uint8").tobytes()),"CLD_valid":sha(vd.astype("uint8").tobytes())},
        altitude_regime="UNKNOWN_PENDING_INDEPENDENT_DSM_AND_METEOROLOGY")

def run(private,expected):
    http=HTTP();r={"schema":"geo-obs-16-seasonal-native/1","executed_utc":now(),"status":"UNKNOWN","cases":[],"physical_validation":False,"ledger_eligible":False,"openEO_processing_jobs":0}
    try:
        frozen=roster();r["roster"]=[{"tile":k[0],"month":k[1],"product":v} for k,v in sorted(frozen.items())]
        selected=[exact(http,frozen[tile,month],tile,month) for tile,month in BATCH]
        # Pin provider identities, not the volatile ordering of JSON response keys.
        identity=[{k:p[k] for k in ("id","name","s3_path","case")} for p in selected]
        digest=sha(canonical(identity));r.update(selection=selected,selection_sha256=digest,status="CATALOGUE_COMPLETE")
        if private:
            if expected!=digest:raise ValueError("public selection changed")
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            for p in selected:
                row={"case":p["case"][0],"parent":p,"assets":{},"status":"UNKNOWN"};r["cases"].append(row)
                try:native(http,store,client,p,row)
                except Exception as exc:row.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
            r["status"]="REAL_NATIVE_SEASONAL" if all(x["status"]=="REAL_NATIVE_SEASONAL" for x in r["cases"]) else "PARTIAL_OR_BLOCKED"
    except Exception as exc:r.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    r.update(http_bytes_received=http.transferred,http_requests=http.requests);r["sha256_receipt"]=sha(canonical(r))
    return r
def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();assert len(BATCH)==4 and len(set(BATCH))==4;return 0
    if not a.out:p.error("--out required")
    if a.private_archive and not re.fullmatch(r"[a-f0-9]{64}",a.expected_selection_sha or ""):p.error("private run requires public digest")
    r=run(a.private_archive,a.expected_selection_sha)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(r["status"],[(x["case"],x["status"]) for x in r["cases"]])
    return 0 if r["status"]==("REAL_NATIVE_SEASONAL" if a.private_archive else "CATALOGUE_COMPLETE") else 2
if __name__=="__main__":raise SystemExit(main())
