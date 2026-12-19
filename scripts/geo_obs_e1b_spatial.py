#!/usr/bin/env python3
"""Authenticated, bounded per-tile spatial diagnostics; never A1/H10 input."""
import argparse
from contextlib import ExitStack
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from geo_obs_e1b_raster_probe import HTTP, s3_client, safe_error, list_nodes, product_s3path, open_asset, suffix, ROLES, S1, lookup_parent, canonical, sha, now
from geo_obs_geo05_synthetic import SOURCES, load_boundary

SAR_CLASSES={"SWS":(110,125),"WDS":(110,115,120)}
MAX_WINDOW_PIXELS=250000
MAX_ASSETS=40

def area_weights(geometry, ds, resolution=60):
    import numpy as np
    import shapely
    from shapely.geometry import box
    from rasterio.windows import Window, from_bounds
    t=ds.transform
    if ds.crs is None or ds.crs.to_epsg()!=32631 or t.b!=0 or t.d!=0 or resolution not in (20,60) or t.a!=resolution or t.e!=-resolution:
        raise ValueError("unexpected native grid")
    clipped=geometry.intersection(box(*ds.bounds))
    if clipped.is_empty or clipped.area<=0:
        return None,None
    w=from_bounds(*clipped.bounds,transform=t)
    c0=max(0,math.floor(w.col_off));r0=max(0,math.floor(w.row_off))
    c1=min(ds.width,math.ceil(w.col_off+w.width));r1=min(ds.height,math.ceil(w.row_off+w.height))
    if c1<=c0 or r1<=r0 or (c1-c0)*(r1-r0)>MAX_WINDOW_PIXELS:
        raise ValueError("invalid or oversized window")
    rows,cols=np.indices((r1-r0,c1-c0))
    left=t.c+(cols+c0)*t.a; top=t.f+(rows+r0)*t.e
    cells=shapely.box(left,top+t.e,left+t.a,top)
    weights=shapely.area(shapely.intersection(cells,clipped))
    if not math.isclose(float(weights.sum()),clipped.area,rel_tol=1e-8,abs_tol=1e-4):
        raise ValueError("area conservation failed")
    return Window(c0,r0,c1-c0,r1-r0),weights

def hist(values,weights):
    import numpy as np
    return {str(int(code)):float(weights[values==code].sum()) for code in np.unique(values[weights>0])}

def pct(mask,weights,total):
    return float(weights[mask].sum()/total*100) if total>0 else None

def quantile(values,weights,q):
    import numpy as np
    positive=weights>0
    values=values[positive]; weights=weights[positive]
    if len(values)==0 or weights.sum()<=0:
        return None
    order=np.argsort(values)
    i=min(len(order)-1,int(np.searchsorted(np.cumsum(weights[order]),q*weights.sum(),side="left")))
    return float(values[order[i]])

def summarize(product,arr,weights,total,target):
    import numpy as np
    covered=float(weights.sum())
    if covered<=0 or covered>total+max(1e-4,total*1e-8):
        raise ValueError("invalid coverage area")
    row={"status":"DIAGNOSTIC_ONLY","total_area_m2":total,"tile_intersection_area_m2":covered,
         "outside_tile_area_m2":max(0.,total-covered),"tile_coverage_pct":100*covered/total,
         "raw_code_area_m2":{role:hist(a,weights) for role,a in arr.items() if role!="acquisition_time"},
         "valid_coverage_denominator":"full_resort_boundary","ledger_eligible":False}
    if product in SAR_CLASSES:
        v=arr["wet_snow" if product=="SWS" else "wet_dry_snow"]
        quality=arr["wet_snow_quality" if product=="SWS" else "wet_dry_snow_quality"]
        classified=np.isin(v,SAR_CLASSES[product])
        valid=classified & (quality<=3)
        row.update(classified_coverage_pct=pct(classified,weights,total),valid_coverage_pct=pct(valid,weights,total),
               high_medium_quality_coverage_pct=pct(valid&(quality<=1),weights,total),
                   forest_masked_pct=pct(v==220,weights,total),radar_geometry_masked_pct=pct(v==200,weights,total),
                   nodata_pct=pct(v==255,weights,total),nonmountain_masked_pct=pct(v==240,weights,total) if product=="SWS" else None,
                   valid_area_m2=float(weights[valid].sum()),qa_valid_classes=[0,1,2,3])
        # Do not publish wet/dry fractions from the provisional WDS class semantics.
        row["coverage_gate"]="DIAGNOSTIC_COVERAGE_OK" if row["valid_coverage_pct"]>=50 else "LOW_COVERAGE"
        return row
    gf=arr["snow"];qa=arr["snow_quality"];quality=qa;flags=arr["quality_flags"];at=arr["acquisition_time"]
    classified=(gf<=100)&(qa<=3)&(flags!=255)
    age=(target-at.astype(np.float64))/3600.
    unknown=classified&((at==0)|(age<0))
    stale=classified&(~unknown)&(age>48)
    valid=classified&(~unknown)&(~stale)
    radar=(flags&128)!=0
    wa=weights[valid]; ages=age[valid]
    total_valid=float(wa.sum())
    p10=quantile(-ages,wa,.1);p90=quantile(-ages,wa,.9)
    spread=p90-p10 if p10 is not None else None
    row.update(classified_coverage_pct=pct(classified,weights,total),valid_coverage_pct=pct(valid,weights,total),
               high_medium_quality_coverage_pct=pct(valid&(quality<=1),weights,total),
               stale_area_m2=float(weights[stale].sum()),stale_pct=pct(stale,weights,total),
               unknown_or_future_at_pct=pct(unknown,weights,total),valid_area_m2=total_valid,
               fresh_radar_pct=pct(valid&radar,weights,total),fresh_optical_pct=pct(valid&(~radar),weights,total),
               fsc_mean_fresh_pct=float((gf[valid]*wa).sum()/total_valid) if total_valid else None,
               age_p90_h=quantile(ages,wa,.9),age_max_h=float(ages[wa>0].max()) if total_valid else None,
               at_spread_h=spread,age_cutoff_h=48,
               coverage_gate="DIAGNOSTIC_COVERAGE_OK" if total_valid/total>=.5 else "LOW_COVERAGE",
               temporal_gate="TEMPORALLY_HETEROGENEOUS" if spread is not None and spread>24 else "NOT_FLAGGED" if spread is not None else "UNKNOWN")
    row["age_sensitivity_coverage_pct"]={str(h):pct(classified&(~unknown)&(age<=h),weights,total) for h in (24,48,72)}
    row["raw_at_area_m2"]=hist(at,weights)
    return row

def xml_lineage(raw,http):
    # XML is provider data, never executed. No raw text, XML, credentials or URLs in receipt.
    if len(raw)>1048576 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unsupported XML")
    root=ET.fromstring(raw)
    candidates=set(S1.findall(raw.decode("utf-8",errors="replace")))
    orbit_tags=[];source_tags=set()
    for element in root.iter():
        tag=element.tag.rsplit("}",1)[-1]
        normalized=re.sub("[^a-z]","",tag.lower())
        value=(element.text or "").strip().upper()
        if normalized in ("orbitdirection","passdirection","orbitpass") and value in ("ASC","DESC","ASCENDING","DESCENDING"):
            orbit_tags.append({"tag":tag,"value":value})
        if any(s in normalized for s in ("source","lineage","orbit","identifier","parent")):
            source_tags.add(tag[:80])
    parents=[]
    for name in sorted(candidates)[:2]:
        try:
            parents.append(lookup_parent(http,name))
        except Exception as e:
            parents.append({"status":"LOOKUP_FAILED",**safe_error(e)})
    return {"xml_sha256":sha(raw),"bytes":len(raw),"exact_s1_parent_candidates":len(candidates),
            "candidate_lookup_cap":2,"parents":parents,"explicit_orbit_tag_candidates":orbit_tags[:20],
            "source_like_tag_names":sorted(source_tags)[:40],
            "orbit_direction":"UNKNOWN","status":"LINEAGE_CANDIDATES_ONLY"}

def run(manifest):
    import numpy as np
    from rasterio.io import MemoryFile
    from shapely.geometry import box
    if len(manifest["samples"])!=10 or len({s["id"] for s in manifest["samples"]})!=10:
        raise ValueError("expected ten unique frozen products")
    target=datetime.fromisoformat(manifest["gfsc_target_utc"].replace("Z","+00:00")).timestamp()
    http=HTTP();client=s3_client("official_default")
    if client is None:
        raise ValueError("missing S3 credentials")
    # Authentication control: no asset transfer if credentials fail.
    control=client.list_objects(Bucket="eodata",Prefix="Sentinel-2/",MaxKeys=1)
    if control.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200:
        raise ValueError("S3 control failed")
    boundaries={s:load_boundary(s) for s in SOURCES}
    report={"schema":"geo-obs-e1b-spatial/0.1","executed_utc":now(),"github_commit":os.getenv("GITHUB_SHA"),
            "observation_class":"satellite_diagnostic_sample","is_synthetic":False,"ledger_eligible":False,
            "source_attribution":"Generated using European Union Copernicus Land Monitoring Service information, accessed through CDSE; adapted diagnostic statistics.",
            "geometry_warning":"OSM resort boundaries, not skiable piste polygons; UTM planar area. Separate tiles may overlap. No mosaicking.",
            "gfsc_target_utc":manifest["gfsc_target_utc"],"products":[]}
    count=0
    for sample in manifest["samples"]:
        p=sample["product"];pid=sample["id"]
        row={"sample":sample,"status":"UNKNOWN","assets":{},"domains":{}}
        report["products"].append(row)
        try:
            if p not in ("GFSC","SWS","WDS"):
                raise ValueError("unexpected product type")
            nodes=list_nodes(http,pid);path=product_s3path(http,pid,sample["name"])
            with ExitStack() as stack:
                datasets={}
                for role,names in ROLES[p].items():
                    candidates=[n for n in nodes if not n["children"] and suffix(n["path"][-1],names)]
                    if len(candidates)!=1 or count>=MAX_ASSETS:
                        raise ValueError("missing/ambiguous role or asset budget")
                    n=candidates[0]
                    if not isinstance(n["size"],int) or not 0<n["size"]<=1048576:
                        raise ValueError("full-asset size cap")
                    asset=open_asset(http,pid,n,None,client,path);count+=1
                    raw=asset.reader.getvalue()
                    mem=stack.enter_context(MemoryFile(raw));ds=stack.enter_context(mem.open())
                    if ds.count!=1 or not np.issubdtype(np.dtype(ds.dtypes[0]),np.integer):
                        raise ValueError("unexpected native band")
                    datasets[role]=ds
                    row["assets"][role]={"path":n["path"],"transfer_evidence":asset.transfer_evidence(),
                                         "dtype":ds.dtypes[0],"nodata":ds.nodata}
                base=next(iter(datasets.values()))
                if any((d.crs,d.transform,d.width,d.height)!=(base.crs,base.transform,base.width,base.height) for d in datasets.values()):
                    raise ValueError("native grid mismatch")
                row["native_footprint"]={"crs":str(base.crs),"bounds":list(base.bounds),"shape":[base.height,base.width],"transform":list(base.transform)[:6]}
                for site,(geometry,source) in boundaries.items():
                    if not geometry.intersects(box(*base.bounds)):
                        row["domains"][site]={"status":"NO_INTERSECTION","geometry":source}
                        continue
                    w,weights=area_weights(geometry,base)
                    if w is None:
                        row["domains"][site]={"status":"NO_INTERSECTION","geometry":source}
                        continue
                    arr={role:d.read(1,window=w) for role,d in datasets.items()}
                    result=summarize(p,arr,weights,float(geometry.area),target)
                    result["geometry"]=source
                    row["domains"][site]=result
            row["status"]="READ_DIAGNOSTIC"
            if p in SAR_CLASSES:
                meta=[n for n in nodes if not n["children"] and n["path"][-1].endswith("_MTD.xml")]
                if len(meta)==1 and count<MAX_ASSETS and 0<meta[0]["size"]<=1048576:
                    try:
                        a=open_asset(http,pid,meta[0],None,client,path);count+=1
                        row["lineage"]=xml_lineage(a.reader.getvalue(),http)
                    except Exception as e:
                        row["lineage"]={"status":"ERROR",**safe_error(e)}
        except Exception as e:
            row.update(status="ERROR",**safe_error(e))
    report.update(http_bytes_received=http.transferred,http_requests=http.requests,asset_count=count)
    report["gate"]="COMPLETE_DIAGNOSTIC" if all(r["status"]=="READ_DIAGNOSTIC" for r in report["products"]) else "PARTIAL"
    return report

def self_test():
    import numpy as np
    w=np.ones((2,2))*3600
    d=summarize("SWS",{"wet_snow":np.array([[110,220],[240,255]]),"wet_snow_quality":np.array([[0,255],[255,255]])},w,14400,0)
    assert d["valid_coverage_pct"]==25 and d["forest_masked_pct"]==25 and d["nonmountain_masked_pct"]==25
    d=summarize("GFSC",{"snow":np.array([[100,100],[0,255]]),"snow_quality":np.array([[0,0],[0,255]]),
        "quality_flags":np.array([[128,0],[0,255]],dtype=np.uint8),"acquisition_time":np.array([[360000,3600],[0,0]])},w,14400,400000)
    assert d["valid_coverage_pct"]==25 and d["stale_pct"]==25 and d["unknown_or_future_at_pct"]==25
    assert d["fresh_radar_pct"]==25 and d["fresh_optical_pct"]==0
    assert d["age_sensitivity_coverage_pct"]=={"24":25,"48":25,"72":25}
    assert d["high_medium_quality_coverage_pct"]==25
    from affine import Affine
    from rasterio.io import MemoryFile
    from shapely.geometry import box
    with MemoryFile() as mem:
        with mem.open(driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:32631",transform=Affine(60,0,500000,0,-60,4700000)) as ds:
            _,weights=area_weights(box(500030,4699940,500120,4700000),ds)
            assert weights.shape==(1,2) and np.allclose(weights,[[1800,3600]])
            assert area_weights(box(0,0,1,1),ds)==(None,None)
    assert quantile(np.array([-1,1,2]),np.array([0,2,0]),.1)==1
    print("spatial diagnostic self-test PASS")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path);parser.add_argument("--out",type=Path);parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test();return 0
    if not args.manifest or not args.out:
        parser.error("--manifest and --out required")
    raw=args.manifest.read_bytes()
    try:
        report=run(json.loads(raw))
    except Exception as e:
        report={"schema":"geo-obs-e1b-spatial/0.1","gate":"ERROR","ledger_eligible":False,**safe_error(e)}
    report["manifest_sha256"]=sha(raw)
    report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("spatial gate="+report["gate"])
    return 0 if report["gate"]=="COMPLETE_DIAGNOSTIC" else 2

if __name__=="__main__":
    raise SystemExit(main())
