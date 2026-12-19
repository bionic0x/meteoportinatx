#!/usr/bin/env python3
"""E1b: public node inventory; optional bounded, authenticated native raster read."""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import urllib.parse as u
import urllib.request as req
import urllib.error
import uuid
try:
    from .geo_obs_transport import Asset, S3Asset, s3_location, SMALL_LIMIT
except ImportError:
    from geo_obs_transport import Asset, S3Asset, s3_location, SMALL_LIMIT

DOWNLOAD="https://download.dataspace.copernicus.eu"
CATALOGUE="https://catalogue.dataspace.copernicus.eu"
TOKEN="https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
HOSTS={"download.dataspace.copernicus.eu","zipper.dataspace.copernicus.eu",
       "catalogue.dataspace.copernicus.eu","identity.dataspace.copernicus.eu"}
PRODUCTS=("FSC","GFSC","SWS","WDS")
AOIS={"alp2500":[1.84,42.28,2.02,42.38],"grandvalira":[1.58,42.49,1.80,42.61]}
S1=re.compile(r"\bS1[A-D]_[A-Z0-9_]+?_\d{8}T\d{6}_\d{8}T\d{6}_\d{6}_[A-F0-9]{6}_[A-F0-9]{4}(?:\.SAFE)?\b")
META_MAX=2*1024*1024
BLOCK=65536
MAX_ASSET_BYTES=8*1024*1024
MAX_TOTAL_BYTES=64*1024*1024
MAX_NODES=200
# Exact suffix candidates, pending product-version audit; never fallback to arbitrary TIFF.
ROLES={"FSC":{"snow_ground":("FSCOG",),"snow_canopy":("FSCTOC",),
              "ground_quality":("FSCOG-QA",),"canopy_quality":("FSCTOC-QA",),
              "quality_flags":("QAFLAGS",),"cloud":("CLD",),"ndsi":("NDSI",)},
       "GFSC":{"snow":("GF",),"acquisition_time":("AT",),"snow_quality":("GF-QA",),
               "quality_flags":("QAFLAGS",)},
       "SWS":{"wet_snow":("WSM",),"wet_snow_quality":("WSM-QA",)},
       "WDS":{"wet_dry_snow":("SSC",),"wet_dry_snow_quality":("SSC-QA",)}}

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def safe_error(exc):
    """Report only diagnostic categories; never exception messages, URLs or signed headers."""
    result={"error_type":type(exc).__name__}
    response=getattr(exc,"response",None)
    if isinstance(response,dict):
        status=response.get("ResponseMetadata",{}).get("HTTPStatusCode")
        code=response.get("Error",{}).get("Code")
        if type(status) is int and 100<=status<=599:
            result["http_status"]=status
        if code in ("AccessDenied","InvalidAccessKeyId","SignatureDoesNotMatch","ExpiredToken","NoSuchKey","NoSuchBucket","PreconditionFailed","InvalidRange","RequestTimeTooSkewed","SlowDown","403","404","412","416","429","503"):
            result["service_code"]=code
    return result

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00","Z")
def product_url(pid):
    return f"{DOWNLOAD}/odata/v1/Products({uuid.UUID(pid)})"
def node_url(pid,parts):
    return product_url(pid)+"".join("/Nodes("+u.quote(p,safe="")+")" for p in parts)
def suffix(name,choices):
    return any(name.upper().endswith("_"+x+".TIF") or name.upper().endswith("_"+x+".TIFF") for x in choices)

class NoRedirect(req.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class HTTP:
    def __init__(self):
        self.opener=req.build_opener(NoRedirect())
        self.transferred=0
        self.requests=0
    def get(self,url,limit=META_MAX,token=None,interval=None,data=None):
        for _ in range(4):
            p=u.urlsplit(url)
            if p.scheme!="https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443):
                raise ValueError("unapproved endpoint or redirect")
            headers={"Accept-Encoding":"identity","User-Agent":"MeteoPortinatx-GEO-OBS/0.1"}
            if token:
                headers["Authorization"]="Bearer "+token
            if interval:
                headers["Range"]=f"bytes={interval[0]}-{interval[1]}"
            if data is not None:
                headers["Content-Type"]="application/x-www-form-urlencoded"
            self.requests+=1
            if self.requests>180 or self.transferred>=MAX_TOTAL_BYTES:
                raise ValueError("run budget exhausted")
            try:
                response=self.opener.open(req.Request(url,headers=headers,data=data),timeout=15)
            except urllib.error.HTTPError as e:
                if e.code in (301,302,303,307,308) and data is None and e.headers.get("Location"):
                    url=u.urljoin(url,e.headers["Location"])
                    e.close()
                    continue
                e.close()
                raise ValueError(f"HTTP_{e.code}") from None
            with response as r:
                if interval:
                    if r.status!=206:
                        raise ValueError(f"range rejected: HTTP_{r.status}")
                    m=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",r.headers.get("Content-Range",""))
                    if not m:
                        raise ValueError("invalid Content-Range")
                    a,b,total=map(int,m.groups())
                    if a!=interval[0] or b!=min(interval[1],total-1) or not a<=b<total:
                        raise ValueError("range mismatch")
                    limit=b-a+1
                else:
                    if r.status!=200:
                        raise ValueError("unexpected full response status")
                    total=None
                if r.headers.get("Content-Encoding","identity").lower()!="identity":
                    raise ValueError("unexpected encoding")
                if limit+1>MAX_TOTAL_BYTES-self.transferred:
                    raise ValueError("run byte budget exhausted")
                raw=r.read(limit+1)
                self.transferred+=len(raw)
                if len(raw)>limit or (interval and len(raw)!=limit):
                    raise ValueError("response size mismatch")
                return raw,total
        raise ValueError("redirect limit")

def authenticate(http):
    if os.getenv("CDSE_ACCESS_TOKEN"):
        return os.environ["CDSE_ACCESS_TOKEN"],"provided_token"
    if os.getenv("CDSE_CLIENT_ID") and os.getenv("CDSE_CLIENT_SECRET"):
        form={"grant_type":"client_credentials","client_id":os.environ["CDSE_CLIENT_ID"],"client_secret":os.environ["CDSE_CLIENT_SECRET"]}
    elif os.getenv("CDSE_USERNAME") and os.getenv("CDSE_PASSWORD"):
        form={"grant_type":"password","client_id":"cdse-public","username":os.environ["CDSE_USERNAME"],"password":os.environ["CDSE_PASSWORD"]}
        if os.getenv("CDSE_TOTP"):
            form["totp"]=os.environ["CDSE_TOTP"]
    else:
        raise ValueError("missing CDSE credentials")
    raw,_=http.get(TOKEN,data=u.urlencode(form).encode())
    token=json.loads(raw).get("access_token")
    if not token:
        raise ValueError("missing access token")
    return token,form["grant_type"]

def list_nodes(http,pid):
    out=[]
    def visit(parts):
        if len(parts)>6 or len(out)>=MAX_NODES:
            raise ValueError("node tree cap")
        raw,_=http.get(node_url(pid,parts)+"/Nodes")
        body=json.loads(raw)
        if body.get("@odata.nextLink") or body.get("@OData.nextLink"):
            raise ValueError("node pagination unsupported")
        nodes=body.get("result")
        if not isinstance(nodes,list):
            raise ValueError("unexpected node response")
        for n in nodes:
            name=n.get("Name") or n.get("Id")
            children=n.get("ChildrenNumber")
            if not isinstance(name,str) or not name or "/" in name or name in (".","..") or not isinstance(children,int) or children<0:
                raise ValueError("unverified node metadata")
            path=parts+[name]
            if len(out)>=MAX_NODES:
                raise ValueError("node count cap")
            out.append({"path":path,"size":n.get("ContentLength"),"children":children})
            if children:
                visit(path)
    visit([])
    return out

S3_PROFILES={
    "official_default":"https://eodata.dataspace.copernicus.eu",
    "official_ams":"https://eodata.ams.dataspace.copernicus.eu",
}

def s3_client(profile=None):
    access=os.getenv("CDSE_S3_ACCESS_KEY")
    secret=os.getenv("CDSE_S3_SECRET_KEY")
    if not (access and secret):
        return None
    profile=profile or os.getenv("CDSE_S3_PROFILE","official_default")
    if profile not in S3_PROFILES:
        raise ValueError("unapproved CDSE S3 profile")
    import boto3
    from botocore.config import Config
    # Match the provider's documented boto3 region and automatic signing/addressing.
    # No custom endpoint, plaintext URL, or user-supplied signing parameters.
    return boto3.session.Session().client("s3",endpoint_url=S3_PROFILES[profile],
                        aws_access_key_id=access,aws_secret_access_key=secret,
                        region_name="default",config=Config(connect_timeout=15,read_timeout=15,
                        retries={"total_max_attempts":1}))

def product_s3path(http,pid,expected_name):
    raw,_=http.get(CATALOGUE+"/odata/v1/Products("+pid+")")
    p=json.loads(raw)
    if p.get("Id")!=pid or p.get("Name")!=expected_name:
        raise ValueError("S3 catalogue identity mismatch")
    return p.get("S3Path")

def open_asset(http,pid,node,token,client=None,s3path=None):
    size=node["size"]
    url=node_url(pid,node["path"])+"/$value"
    if client is not None and (not token or size>SMALL_LIMIT):
        bucket,key=s3_location(s3path,node["path"])
        backend=S3Asset(client,bucket,key,size,http)
        return Asset(backend,url,None,size,"cdse_s3")
    if not token:
        raise ValueError("no authorized transport")
    return Asset(http,url,token,size,"odata_download")

def audit_raster(http,pid,node,token,client=None,s3path=None):
    import rasterio
    import numpy as np
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds,Window
    asset=open_asset(http,pid,node,token,client,s3path)
    reader=asset.reader
    def opener(path,mode="rb"):
        if str(path).split("/")[-1]!="asset.tif" or "w" in mode:
            raise FileNotFoundError("no sidecar access")
        return reader
    windows={}
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        with rasterio.open("asset.tif",opener=opener) as src:
            if not src.crs:
                raise ValueError("missing CRS")
            for site,bbox in AOIS.items():
                bounds=transform_bounds("EPSG:4326",src.crs,*bbox)
                left,bottom,right,top=src.bounds
                x1,y1,x2,y2=max(bounds[0],left),max(bounds[1],bottom),min(bounds[2],right),min(bounds[3],top)
                if x1>=x2 or y1>=y2:
                    windows[site]={"status":"NO_INTERSECTION"}
                    continue
                w=from_bounds(x1,y1,x2,y2,src.transform)
                col=max(0,math.ceil(w.col_off)); row=max(0,math.ceil(w.row_off))
                end_col=min(src.width,math.floor(w.col_off+w.width)); end_row=min(src.height,math.floor(w.row_off+w.height))
                if end_col<=col or end_row<=row:
                    windows[site]={"status":"NO_FULL_PIXEL"}
                    continue
                # Fixed central sample, at most 32x32; diagnostic, not sector coverage.
                width=min(32,end_col-col); height=min(32,end_row-row)
                col+=(end_col-col-width)//2; row+=(end_row-row-height)//2
                win=Window(col,row,width,height)
                arr=src.read(1,window=win)
                if not np.issubdtype(arr.dtype,np.integer):
                    raise ValueError("noninteger native code layer")
                vals,counts=np.unique(arr,return_counts=True)
                windows[site]={"status":"READ","window_px":[col,row,width,height],
                               "raw_values":[[int(v),int(c)] for v,c in zip(vals,counts)],
                               "sample_sha256":sha(arr.tobytes())}
            info={"crs":str(src.crs),"shape":[src.height,src.width],"dtype":src.dtypes[0],
                  "nodata":src.nodata if src.nodata is None or math.isfinite(src.nodata) else None,
                  "resolution":list(src.res),"block_shapes":src.block_shapes,
                  "is_tiled":src.is_tiled,"windows":windows}
    evidence=asset.transfer_evidence({site:w["sample_sha256"] for site,w in windows.items() if w["status"]=="READ"})
    info["transfer_evidence"]=evidence
    read=any(w["status"]=="READ" for w in windows.values())
    info["status"]="READ_FULL_ASSET" if read and asset.mode=="BOUNDED_FULL_ASSET" else "READ_PARTIAL" if read and evidence["partial_transfer"] else "NOT_PROVEN"
    return info

def lookup_parent(http,name):
    clean=name.removesuffix(".SAFE")
    filt=f"Collection/Name eq 'SENTINEL-1' and (Name eq '{clean}' or Name eq '{clean}.SAFE')"
    raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+u.urlencode({"$filter":filt,"$expand":"Attributes","$top":2}))
    result=json.loads(raw).get("value",[])
    if len(result)!=1:
        return {"parent":clean,"orbit":"UNKNOWN","matches":len(result)}
    p=result[0]
    attrs={str(a.get("Name","")).lower():a.get("Value") for a in p.get("Attributes",[])}
    orbit={"ASCENDING":"ASC","DESCENDING":"DESC","ASC":"ASC","DESC":"DESC"}.get(str(attrs.get("orbitdirection","")).upper(),"UNKNOWN")
    return {"parent":p.get("Name"),"id":p.get("Id"),"orbit":orbit,
            "relative_orbit":attrs.get("relativeorbitnumber"),"sensing_start":(p.get("ContentDate") or {}).get("Start"),
            "catalogue_response_sha256":sha(raw)}

def lineage(http,pid,nodes,token,client=None,s3path=None):
    parents=set(); files=[]
    for n in nodes:
        if n["children"] or not isinstance(n["size"],int) or not 0<n["size"]<=META_MAX or not n["path"][-1].lower().endswith((".xml",".json",".txt")):
            continue
        if len(files)>=5:
            break
        asset=open_asset(http,pid,n,token,client,s3path)
        if asset.mode!="BOUNDED_FULL_ASSET":
            continue
        raw=asset.reader.read()
        files.append({"path":n["path"],"sha256":sha(raw),"bytes":len(raw),"transfer_evidence":asset.transfer_evidence()})
        parents.update(p.removesuffix(".SAFE") for p in S1.findall(raw.decode("utf-8",errors="replace")))
    lookups=[lookup_parent(http,p) for p in sorted(parents)[:12]]
    directions={p["orbit"] for p in lookups}
    direction=next(iter(directions)) if len(directions)==1 and directions<= {"ASC","DESC"} and len(parents)==len(lookups) else "MIXED" if {"ASC","DESC"}<=directions else "UNKNOWN"
    return {"metadata_files":files,"parent_count":len(parents),"parents":lookups,"orbit_direction_candidate":direction,
            "status":"CANDIDATE_ONLY","reason":"Parent attribution to specific pixels/tile not yet audited"}

def select_inventory(data):
    digest=data.get("sha256_receipt")
    # E1a canonical implementation uses ensure_ascii=False; receipts use ASCII keys and data.
    raw=json.dumps({k:v for k,v in data.items() if k!="sha256_receipt"},sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    if digest!=sha(raw):
        raise ValueError("inventory checksum mismatch")
    selected={}
    for p in PRODUCTS:
        site_items={q["site"]:{i["id"]:i for i in q["items"] if i.get("online") is True}
                    for q in data["queries"] if q["product"]==p and q["status"]=="FOUND"}
        common=set.intersection(*(set(site_items[s]) for s in AOIS))
        if not common:
            raise ValueError("no shared sample")
        item=max((site_items["alp2500"][x] for x in common),key=lambda x:(x["catalogue_content_start"],x["id"]))
        selected[p]={"id":str(uuid.UUID(item["id"])),"name":item["name"]}
    return selected

def self_test():
    assert S1.search("S1D_IW_GRDH_1SDV_20261217T060012_20261217T060037_067000_081234_ABCD.SAFE")
    assert suffix("x_QAFLAGS.tif",("QAFLAGS",)) and not suffix("x_QAFLAGS_extra.tif",("QAFLAGS",))
    assert suffix("x_WSM-QA.tif",ROLES["SWS"]["wet_snow_quality"])
    assert suffix("x_SSC.tif",ROLES["WDS"]["wet_dry_snow"])
    assert not suffix("x_SSC-QA.tif",ROLES["WDS"]["wet_dry_snow"])
    assert safe_error(ValueError("secret not to be echoed"))=={"error_type":"ValueError"}
    print("E1b synthetic assertions passed")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--inventory",type=Path)
    group.add_argument("--manifest",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--authenticated",action="store_true")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test(); return 0
    if not (args.out and (args.inventory or args.manifest)):
        parser.error("provide inventory or manifest and output")
    raw=(args.inventory or args.manifest).read_bytes()
    source=json.loads(raw)
    targets=select_inventory(source) if args.inventory else source["samples"]
    if set(targets)!=set(PRODUCTS):
        raise ValueError("four exact product types required")
    http=HTTP()
    token=None
    client=None
    report={"probe":"GEO-OBS-E1b/0.2","executed_utc":now(),"input_sha256":sha(raw),
            "github_commit":os.getenv("GITHUB_SHA"),"github_run_id":os.getenv("GITHUB_RUN_ID"),
            "observation_class":"satellite_diagnostic_sample","ledger_eligible":False,
            "source_attribution":"Generated using European Union\u0027s Copernicus Land Monitoring Service information; CDSE (https://dataspace.copernicus.eu/), adapted diagnostic window statistics; no EU endorsement.",
            "source_data_policy":"https://land.copernicus.eu/en/data-policy",
            "auth":"NOT_REQUESTED","products":{},"e2":"NOT_TESTED"}
    if args.authenticated:
        try:
            client=s3_client()
        except Exception as e:
            report["s3_auth"]="FAILED_"+type(e).__name__
        try:
            token,mode=authenticate(http); report["auth"]=mode
        except Exception as e:
            report["auth"]="S3_ONLY" if client is not None else "FAILED_"+type(e).__name__
        if client is not None:
            report["s3_profile"]=os.getenv("CDSE_S3_PROFILE","official_default")
    for p,info in targets.items():
        row={"sample":info,"nodes":[],"roles":{},"status":"UNKNOWN"}
        report["products"][p]=row
        try:
            pid=str(uuid.UUID(info["id"]))
            nodes=list_nodes(http,pid); row["nodes"]=nodes
            s3path=product_s3path(http,pid,info["name"]) if client is not None else None
            for role,names in ROLES[p].items():
                candidates=[n for n in nodes if not n["children"] and suffix(n["path"][-1],names)]
                row["roles"][role]={"candidates":[n["path"] for n in candidates],"status":"UNRESOLVED"}
                if len(candidates)==1:
                    row["roles"][role]["status"]="IDENTIFIED"
                    if token or client is not None:
                        try:
                            row["roles"][role]["raster"]=audit_raster(http,pid,candidates[0],token,client,s3path)
                        except Exception as e:
                            row["roles"][role]["raster"]={"status":"ERROR",**safe_error(e)}
            if (token or client is not None) and p in ("SWS","WDS"):
                row["lineage"]=lineage(http,pid,nodes,token,client,s3path)
            row["status"]="NODES_LISTED"
        except Exception as e:
            row["status"]="ERROR"; row.update(safe_error(e))
    report["http_bytes_received"]=http.transferred
    report["http_requests"]=http.requests
    report["nodes_gate"]="PASS" if all(r["status"]=="NODES_LISTED" for r in report["products"].values()) else "PARTIAL"
    role_results=[x.get("raster",{}).get("status") for r in report["products"].values() for x in r["roles"].values()]
    report["roles_gate"]="PASS" if set(report["products"])==set(PRODUCTS) and all(set(r["roles"])==set(ROLES[p]) and all(x["status"]=="IDENTIFIED" for x in r["roles"].values()) for p,r in report["products"].items()) else "PARTIAL"
    report["raster_gate"]="SAMPLE_READ_VERIFIED" if (token or client is not None) and report["roles_gate"]=="PASS" and len(role_results)==sum(map(len,ROLES.values())) and all(x in ("READ_PARTIAL","READ_FULL_ASSET") for x in role_results) and report["nodes_gate"]=="PASS" else "NOT_PROVEN"
    report["e1b"]="PENDING_REVIEW" if report["raster_gate"]=="SAMPLE_READ_VERIFIED" else "NOT_PROVEN"
    report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("nodes="+report["nodes_gate"]+" raster="+report["raster_gate"])
    return 0 if (report["raster_gate"]=="SAMPLE_READ_VERIFIED" if args.authenticated else report["nodes_gate"]=="PASS" and report["roles_gate"]=="PASS") else 2

if __name__=="__main__":
    raise SystemExit(main())
