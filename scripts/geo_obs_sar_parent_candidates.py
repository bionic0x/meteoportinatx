#!/usr/bin/env python3
"""Public SAR parent candidate search; temporal/footprint match is NOT lineage proof."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import urllib.parse
from geo_obs_e1b_raster_probe import HTTP, CATALOGUE, canonical, sha, now, safe_error

NAME=re.compile(r"^CLMS_WSI_(SWS|WDS)_060m_T31T[A-Z]{2}_(\d{8}T\d{6})_(S1[A-D])_V200$")
# Discovery envelope only. Do not equate spatial query membership to actual native raster coverage.
AOI="POLYGON((1.50 42.24,2.08 42.24,2.08 42.68,1.50 42.68,1.50 42.24))"
MAX_QUERIES=24

def utc(t):
    return t.isoformat(timespec="seconds").replace("+00:00","Z")

def query_for(name):
    m=NAME.fullmatch(name)
    if not m:
        raise ValueError("unexpected SAR product name")
    t=datetime.strptime(m.group(2),"%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    platform=m.group(3)
    start=utc(t-timedelta(minutes=10));end=utc(t+timedelta(minutes=10))
    filt=(f"Collection/Name eq 'SENTINEL-1' and startswith(Name,'{platform}_IW_GRD') "
          f"and ContentDate/Start le {end} and ContentDate/End ge {start} "
          f"and OData.CSC.Intersects(area=geography'SRID=4326;{AOI}')")
    url=CATALOGUE+"/odata/v1/Products?"+urllib.parse.urlencode({"$filter":filt,"$expand":"Attributes","$top":50})
    return url,{"platform":platform,"nominal_product_time_utc":utc(t),"search_start_utc":start,"search_end_utc":end}

def audit(http,name):
    url,criteria=query_for(name)
    raw,_=http.get(url)
    body=json.loads(raw)
    if not isinstance(body.get("value"),list):
        raise ValueError("unexpected catalogue result")
    results=[]
    for p in body["value"]:
        if not str(p.get("Name","")).startswith(criteria["platform"]+"_IW_GRD"):
            raise ValueError("unexpected candidate")
        attrs={str(a.get("Name","")).lower():a.get("Value") for a in p.get("Attributes",[])}
        orbit={"ASCENDING":"ASC","DESCENDING":"DESC","ASC":"ASC","DESC":"DESC"}.get(str(attrs.get("orbitdirection","")).upper(),"UNKNOWN")
        results.append({"id":p.get("Id"),"name":p.get("Name"),"orbit_direction":orbit,
                        "relative_orbit":attrs.get("relativeorbitnumber"),"content_date":p.get("ContentDate")})
    truncated=bool(body.get("@odata.nextLink") or body.get("@OData.nextLink")) or len(results)>=50
    directions=sorted({x["orbit_direction"] for x in results})
    return {"criteria":criteria,"response_sha256":sha(raw),"candidate_count":len(results),
            "truncated":truncated,"candidates":results,"candidate_directions":directions,
            "orbit_direction":"UNKNOWN","status":"CANDIDATES_ONLY" if results else "EMPTY"}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifests",nargs="+",type=Path);parser.add_argument("--out",type=Path);parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        _,r=query_for("CLMS_WSI_SWS_060m_T31TCH_20261217T174625_S1D_V200")
        assert r["platform"]=="S1D" and r["search_start_utc"]=="2026-12-17T17:36:25Z"
        try:
            query_for("invalid")
        except ValueError:
            pass
        else:
            raise AssertionError("invalid name accepted")
        print("SAR candidate self-test PASS")
        return 0
    if not args.manifests or not args.out:
        parser.error("--manifests and --out required")
    entries={}
    for path in args.manifests:
        for x in json.loads(path.read_text())["samples"]:
            if x["product"] in ("SWS","WDS"):
                entries[x["id"]]=x["name"]
    if not entries or len(entries)>MAX_QUERIES:
        raise ValueError("candidate query budget")
    http=HTTP();cache={};rows=[]
    for pid,name in entries.items():
        try:
            url,_=query_for(name)
            if url not in cache:
                cache[url]=audit(http,name)
            r=cache[url]
        except Exception as e:
            r={"status":"ERROR","orbit_direction":"UNKNOWN",**safe_error(e)}
        rows.append({"clms_id":pid,"clms_name":name,**r})
    report={"schema":"geo-obs-sar-candidate/0.1","executed_utc":now(),"observation_class":"metadata_diagnostic",
            "ledger_eligible":False,"warning":"platform/time/envelope candidate search only; no parent proven; no orbit inferred from time",
            "rows":rows,"http_requests":http.requests,"http_bytes_received":http.transferred,
            "gate":"COMPLETE_DIAGNOSTIC" if all(r["status"]!="ERROR" and not r.get("truncated",False) for r in rows) else "PARTIAL"}
    report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("SAR candidate gate="+report["gate"])
    return 0 if report["gate"]=="COMPLETE_DIAGNOSTIC" else 2

if __name__=="__main__":
    raise SystemExit(main())
