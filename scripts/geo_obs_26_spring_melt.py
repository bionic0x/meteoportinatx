#!/usr/bin/env python3
"""Frozen two-site spring/melt sampling, never select by optical quality/outcomes."""
import argparse, json, re
from pathlib import Path
from urllib.parse import urlencode
from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
import geo_obs_16_seasonal_native as native

PERIODS=(("03","2025-03-15","2025-03-25"),("05","2025-05-15","2025-05-25"))
TILES=("T31TDG","T31TCH")
PREFIX="geo/runs/s2-spring-melt-20261220"
native.PREFIX=PREFIX
def select(http,tile,month,start,end):
    filt=f"Collection/Name eq 'SENTINEL-2' and contains(Name,'_MSIL2A_') and contains(Name,'_N0511_') and contains(Name,'_{tile}_') and ContentDate/Start ge {start}T00:00:00.000Z and ContentDate/Start lt {end}T00:00:00.000Z"
    raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":filt,"$select":"Name,Id,ContentDate,Online","$top":40,"$orderby":"ContentDate/Start asc"}))
    d=json.loads(raw);rows=d["value"]
    if d.get("@odata.nextLink") or d.get("@OData.nextLink") or len(rows)>=40:raise ValueError("unbounded catalogue")
    names=[]
    for p in rows:
        n=p["Name"].removesuffix(".SAFE")
        if not re.fullmatch(rf"S2[ABC]_MSIL2A_2025{month}[0-9]{{2}}T[0-9]{{6}}_N0511_R[0-9]{{3}}_{tile}_[0-9]{{8}}T[0-9]{{6}}",n):raise ValueError("unexpected product")
        if not start<=p["ContentDate"]["Start"][:10]<end:raise ValueError("outside fixed dates")
        names.append(n)
    if not names or len(set(names))!=len(names):raise ValueError("empty or duplicated stratum")
    # Earliest datatake, deterministic full name tie-break; no cloud/snow/availability filter.
    name=min(names,key=lambda n:(n.split("_")[2],n))
    p=native.exact(http,name,tile,month)
    return p,raw,{"tile":tile,"month":month,"window":[start,end],"candidates":len(rows),"selected":name,"catalogue_sha256":sha(raw)}
def run(private,expected):
    http=HTTP();out={"schema":"geo-obs-26-spring-melt/1","executed_utc":now(),"status":"UNKNOWN","physical_validation":False,"ledger_eligible":False,"openEO_processing_jobs":0,"cases":[],"roster":[]}
    try:
        selected=[];originals=[]
        for month,start,end in PERIODS:
            for tile in TILES:
                p,raw,rec=select(http,tile,month,start,end);selected.append(p);originals.append(raw);out["roster"].append(rec)
        ident=[{k:p[k] for k in ("id","name","s3_path","case")} for p in selected]
        out.update(selection_sha256=sha(canonical(ident)),status="CATALOGUE_COMPLETE")
        if private:
            if expected!=out["selection_sha256"]:raise ValueError("frozen selection changed")
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise ValueError("missing authorized credentials")
            for p,raw in zip(selected,originals):
                case=p["case"][0];row={"case":case,"parent":p,"assets":{},"status":"UNKNOWN"};out["cases"].append(row)
                path=f"{PREFIX}/{case}/{sha(raw)}-catalogue.json";store.put(path,raw)
                if store.get(path)!=raw:raise ValueError("catalogue readback")
                row["catalogue_archive"]={"path":path,"bytes":len(raw),"sha256":sha(raw),"readback_verified":True}
                try:native.native(http,store,client,p,row)
                except Exception as e:row.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
            out["status"]="REAL_NATIVE_SEASONAL" if all(r["status"]=="REAL_NATIVE_SEASONAL" for r in out["cases"]) else "PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(http_bytes_received=http.transferred,http_requests=http.requests)
    out["sha256_receipt"]=sha(canonical(out));return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        native.self_test();assert len(PERIODS)*len(TILES)==4 and {m for m,_,_ in PERIODS}.isdisjoint({"01","04","07","10"})
    else:
        if a.private_archive and not re.fullmatch(r"[a-f0-9]{64}",a.expected_selection_sha or ""):p.error("private run requires selection")
        d=run(a.private_archive,a.expected_selection_sha)
        with a.out.open("xb") as f:f.write(canonical(d))
        print(d["status"])
        raise SystemExit(0 if d["status"]==("REAL_NATIVE_SEASONAL" if a.private_archive else "CATALOGUE_COMPLETE") else 2)
