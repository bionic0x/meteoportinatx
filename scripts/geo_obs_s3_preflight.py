#!/usr/bin/env python3
"""Minimal authenticated S3 diagnosis: metadata listings and one bounded range, no raster."""
import argparse
import json
import os
from pathlib import Path
from geo_obs_e1b_raster_probe import HTTP, s3_client, safe_error, list_nodes, product_s3path, canonical, sha, now, suffix, ROLES
from geo_obs_transport import S3Asset, s3_location

def diagnose(manifest):
    report={"schema":"geo-obs-s3-preflight/0.1","executed_utc":now(),"commit":os.getenv("GITHUB_SHA"),
            "observation_class":"transport_diagnostic","ledger_eligible":False,"products":{},
            "credential_checks":{}}
    for key in ("CDSE_S3_ACCESS_KEY","CDSE_S3_SECRET_KEY"):
        val=os.getenv(key,"")
        report["credential_checks"][key]={"present":bool(val),"surrounding_whitespace":val!=val.strip()}
    if not all(x["present"] and not x["surrounding_whitespace"] for x in report["credential_checks"].values()):
        report["verdict"]="CHECK_SECRET_FORMAT"
        return report
    http=HTTP()
    report["profile_checks"]={}
    client=None
    for profile in ("official_default","official_ams"):
        try:
            candidate=s3_client(profile)
            if candidate is None:
                raise ValueError("no client")
            # ListObjects v1 matches the provider's documented Bucket.objects.filter.
            r=candidate.list_objects(Bucket="eodata",Prefix="Sentinel-2/",MaxKeys=1)
            if r.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200:
                raise ValueError("unexpected list status")
            report["profile_checks"][profile]={"status":"OK","object_count":len(r.get("Contents",[]))}
            report["selected_profile"]=profile
            client=candidate
            break
        except Exception as e:
            report["profile_checks"][profile]={"status":"ERROR",**safe_error(e)}
    if client is None:
        checks=report["profile_checks"].values()
        report["verdict"]="SIGNATURE_REJECTED" if all(x.get("service_code")=="SignatureDoesNotMatch" for x in checks) else "CONTROL_ACCESS_NOT_PROVEN"
        return report
    def listing(bucket,prefix,cap):
        response=client.list_objects(Bucket=bucket,Prefix=prefix,MaxKeys=cap)
        if response.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200:
            raise ValueError("unexpected list status")
        return response
    for p,info in manifest["samples"].items():
        row={"status":"UNKNOWN"}; report["products"][p]=row
        try:
            nodes=list_nodes(http,info["id"])
            path=product_s3path(http,info["id"],info["name"])
            candidates=[n for n in nodes if not n["children"] and any(suffix(n["path"][-1],v) for v in ROLES[p].values())]
            if not candidates:
                raise ValueError("no native candidates")
            bucket,key=s3_location(path,candidates[0]["path"])
            prefix=key.rsplit("/",1)[0]+"/"
            row["catalogue_and_nodes"]="MATCH"
        except Exception as e:
            row.update(status="CATALOGUE_ERROR",**safe_error(e));continue
        try:
            r=listing(bucket,prefix,64)
            objects={o["Key"]:o.get("Size") for o in r.get("Contents",[])}
            expected=[(s3_location(path,n["path"])[1],n["size"]) for n in candidates]
            row["prefix_listing"]={"status":"OK","object_count":len(objects),"truncated":bool(r.get("IsTruncated")),
                  "expected_assets":len(expected),"exact_name_and_size_matches":sum(objects.get(k)==s for k,s in expected)}
        except Exception as e:
            row["prefix_listing"]={"status":"ERROR",**safe_error(e)}
        # Only one HEAD per product, and at most one byte GET on WSM, even if list is forbidden.
        try:
            asset=S3Asset(client,bucket,key,candidates[0]["size"],http)
            row["head"]={"status":"OK","declared_size_matches":True}
        except Exception as e:
            row["head"]={"status":"ERROR",**safe_error(e)};row["status"]="HEAD_DENIED_OR_UNVERIFIED";continue
        if p=="SWS":
            try:
                raw,size=asset.get("",interval=(0,0))
                row["range"]={"status":"OK","bytes":len(raw),"total":size,"sha256_range":sha(raw)}
            except Exception as e:
                row["range"]={"status":"ERROR",**safe_error(e)};row["status"]="RANGE_UNVERIFIED";continue
        row["status"]="HEAD_VERIFIED"
    report["verdict"]="READY_FOR_SAMPLE" if len(report["products"])==4 and all(x["status"]=="HEAD_VERIFIED" for x in report["products"].values()) else "ACCESS_NOT_PROVEN"
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    try:
        report=diagnose(json.loads(args.manifest.read_text()))
    except Exception as e:
        report={"schema":"geo-obs-s3-preflight/0.1","executed_utc":now(),"verdict":"ERROR",**safe_error(e)}
    report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("S3 preflight:",report["verdict"])
    return 0 if report["verdict"]=="READY_FOR_SAMPLE" else 2

if __name__=="__main__":
    raise SystemExit(main())
