#!/usr/bin/env python3
"""Frozen temporal/baseline comparison on the same T31TDG footprint, not causal PB isolation."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlencode
import uuid

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_morphology_holdout import inventory, validate_xml, read_window, metrics, self_test
from geo_obs_s2_native_contrast import xml_root, one_text, array_sha
from geo_obs_s2_quality_masks import full_read

TILE="T31TDG"
BOUNDS=(409300,4688500,410300,4689500)
# Predeclared historical products, no cloud or snow filter, no optimization on masks.
STRATA=(("PB0500","2021-01-01","2021-02-01","0500"),
        ("PB0510","2024-01-01","2024-02-01","0510"),
        ("PB0511","2025-01-01","2025-02-01","0511"))
PREFIX="geo/runs/s2-morphology-historical-20261220"

def choose(items,stratum):
    key,first,last,pb=stratum
    choices=[]
    for p in items:
        name=p["Name"].removesuffix(".SAFE")
        m=re.fullmatch(rf"(S2[ABC])_MSIL2A_(\d{{8}})T\d{{6}}_N{pb}_R\d{{3}}_{TILE}_\d{{8}}T\d{{6}}",name)
        if not m:
            raise ValueError("unexpected historical identity")
        day=m[2];iso=f"{day[:4]}-{day[4:6]}-{day[6:8]}"
        if not first<=iso<last:
            raise ValueError("unexpected sensing date")
        path=p["S3Path"]
        if not path.startswith("/eodata/Sentinel-2/") or path.split("/")[-1] not in (name,name+".SAFE") or any(x in (".","..","") for x in path.strip("/").split("/")):
            raise ValueError("unsafe SAFE path")
        if p["Online"] is True:
            choices.append({"id":str(uuid.UUID(p["Id"])),"name":name,"s3_path":path,"case":[key,m[1],day,TILE,iso+"T",BOUNDS]})
    # Earliest datatake, then stable name and UUID. Retain all candidates, no mask-based selection.
    choices.sort(key=lambda x:(x["name"].split("_")[2],x["name"],x["id"]))
    return choices

def discover(http):
    selection=[];rows=[]
    for stratum in STRATA:
        key,first,last,pb=stratum
        filt=f"Collection/Name eq 'SENTINEL-2' and contains(Name,'_MSIL2A_') and contains(Name,'_N{pb}_') and contains(Name,'_{TILE}_') and ContentDate/Start ge {first}T00:00:00.000Z and ContentDate/Start lt {last}T00:00:00.000Z"
        raw,_=http.get(CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":filt,"$select":"Id,Name,S3Path,Online,ContentDate","$top":100}))
        d=json.loads(raw)
        if d.get("@odata.nextLink") or d.get("@OData.nextLink") or len(d["value"])>=100:
            raise ValueError("incomplete historical catalogue")
        choices=choose(d["value"],stratum)
        rows.append({"stratum":list(stratum),"catalogue_sha256":sha(raw),"returned":len(d["value"]),"online_candidates":choices})
        if choices:
            selection.append(choices[0])
    return rows,selection

def run(private,expected_selection_sha):
    http=HTTP();r={"schema":"geo-obs-historical-baselines/1","executed_utc":now(),"status":"UNKNOWN",
                   "frozen_strata":STRATA,"cases":[],"ledger_eligible":False,"physical_validation":False,
                   "openEO_processing_jobs":0,"same_acquisition_cross_baseline":False}
    try:
        candidates,selection=discover(http)
        r.update(catalogue=candidates,selection=selection,selection_sha256=sha(canonical(selection)))
        if len(selection)!=len(STRATA):
            raise ValueError("one or more historical strata missing; no substitution")
        r["status"]="CATALOGUE_COMPLETE"
        if private:
            if expected_selection_sha!=r["selection_sha256"]:
                raise ValueError("catalogue selection changed since public contract")
            from archive_store import GDriveStore
            store=GDriveStore();client=s3_client("official_default")
            if client is None:raise PermissionError("missing authorized CDSE credentials")
            for p in selection:
                case=p["case"];row={"case":case[0],"parent":p,"assets":{},"status":"UNKNOWN"};r["cases"].append(row)
                try:
                    items=inventory(client,http,p,case);originals={}
                    for role,item in items.items():
                        data=full_read(client,http,item);h=sha(data);path=f"{PREFIX}/{case[0]}/{h}-{item['key'].split('/')[-1]}"
                        store.put(path,data)
                        if store.get(path)!=data:raise ValueError("private readback")
                        originals[role]=data;row["assets"][role]={"sha256":h,"bytes":len(data),"path":path,"readback_verified":True}
                    prod=xml_root(originals["product_xml"]);tile=xml_root(originals["tile_xml"])
                    sensing,origin=validate_xml(prod,tile,p,items,case)
                    pb=next(x[3] for x in STRATA if x[0]==case[0])
                    baseline=one_text(prod,"PROCESSING_BASELINE")
                    if baseline.replace(".","")!=pb or "N"+baseline not in one_text(tile,"TILE_ID"):
                        raise ValueError("historical baseline XML mismatch")
                    snw,vs=read_window(originals["SNW"],case[5],origin,1);scl,vc=read_window(originals["SCL"],case[5],origin,0)
                    row.update(baseline=baseline,sensing_time=sensing,window_hashes={"SNW":array_sha(snw),"SCL":array_sha(scl),
                       "SNW_valid":sha(vs.astype("uint8").tobytes()),"SCL_valid":sha(vc.astype("uint8").tobytes())},
                       diagnostic=metrics(snw,scl,vs,vc),status="REAL_NATIVE_HISTORICAL")
                except Exception as exc:
                    row.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
            r["status"]="REAL_NATIVE_HISTORICAL" if all(x["status"]=="REAL_NATIVE_HISTORICAL" for x in r["cases"]) else "PARTIAL_OR_BLOCKED"
    except Exception as exc:
        r.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    r.update(http_bytes_received=http.transferred,http_requests=http.requests)
    r["sha256_receipt"]=sha(canonical(r));return r

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--expected-selection-sha");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test()
        st=STRATA[0]
        def product(day,ident):
            name=f"S2A_MSIL2A_202101{day}T105451_N0500_R051_T31TDG_20240101T000000"
            return {"Id":ident,"Name":name,"S3Path":"/eodata/Sentinel-2/test/"+name+".SAFE","Online":True}
        choices=choose([product("15","00000000-0000-0000-0000-000000000002"),product("02","00000000-0000-0000-0000-000000000001")],st)
        assert choices[0]["case"][2]=="20210102" and len(choices)==2
        print("Historical deterministic catalogue selection PASS")
        return 0
    if not a.out:p.error("--out required")
    if a.private_archive and not re.fullmatch(r"[a-f0-9]{64}",a.expected_selection_sha or ""):p.error("private run requires public selection digest")
    r=run(a.private_archive,a.expected_selection_sha)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(r["status"],[(x["case"],x["status"]) for x in r["cases"]])
    return 0 if r["status"]==("REAL_NATIVE_HISTORICAL" if a.private_archive else "CATALOGUE_COMPLETE") else 2
if __name__=="__main__":raise SystemExit(main())
