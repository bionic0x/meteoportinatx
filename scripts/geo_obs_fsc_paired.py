#!/usr/bin/env python3
"""Paired FSC-OG/TOC on exact common native pixels; diagnostic only."""
import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
from geo_obs_e1b_raster_probe import HTTP, s3_client, safe_error, list_nodes, product_s3path, open_asset, suffix, ROLES, canonical, sha, now
from geo_obs_e1b_spatial import area_weights, hist, pct, quantile
from geo_obs_geo05_synthetic import SOURCES, load_boundary

ROUTE={"masella":"T31TDG","la-molina":"T31TDG","grandvalira":"T31TCH"}
ROLES_FSC=("snow_ground","snow_canopy","ground_quality","canopy_quality","quality_flags")

def summarize(arr,w,total):
    import numpy as np
    if w.sum()<=0 or w.sum()>total+max(.0001,total*1e-8):
        raise ValueError("invalid overlap area")
    if any(v.shape!=w.shape or v.dtype!=np.uint8 for v in arr.values()):
        raise ValueError("unexpected native code shape/type")
    og=arr["snow_ground"];toc=arr["snow_canopy"]
    qog=arr["ground_quality"];qtoc=arr["canopy_quality"]
    v_og=(og<=100)&(qog<=3)
    v_toc=(toc<=100)&(qtoc<=3)
    paired=v_og&v_toc&(w>0)
    strict=paired&(qog<=1)&(qtoc<=1)
    delta=og.astype(np.int16)-toc.astype(np.int16)
    def mean(x,mask):
        ww=w[mask]
        return float(np.average(x[mask],weights=ww)) if ww.sum()>0 else None
    def stats(mask):
        area=float(w[mask].sum())
        return {"joint_area_m2":area,"joint_coverage_pct":100*area/total,
                "og_mean_pct":mean(og,mask),"toc_mean_pct":mean(toc,mask),
                "og_minus_toc_mean_pp":mean(delta,mask),
                "og_minus_toc_p10_pp":quantile(delta[mask],w[mask],.1),
                "og_minus_toc_median_pp":quantile(delta[mask],w[mask],.5),
                "og_minus_toc_p90_pp":quantile(delta[mask],w[mask],.9),
                "positive_delta_area_pct_of_joint":pct(mask&(delta>0),w,area),
                "negative_delta_area_pct_of_joint":pct(mask&(delta<0),w,area),
                "equal_area_pct_of_joint":pct(mask&(delta==0),w,area)}
    coverage=float(w.sum()/total*100)
    return {"status":"DIAGNOSTIC_ONLY","ledger_eligible":False,
            "total_area_m2":total,"tile_intersection_area_m2":float(w.sum()),
            "tile_coverage_pct":coverage,"outside_tile_area_m2":max(0.,total-float(w.sum())),
            "og_valid_coverage_pct":pct(v_og,w,total),"toc_valid_coverage_pct":pct(v_toc,w,total),
            "og_only_coverage_pct":pct(v_og&(~v_toc),w,total),"toc_only_coverage_pct":pct(v_toc&(~v_og),w,total),
            "og_mean_on_own_support_pct":mean(og,v_og),"toc_mean_on_own_support_pct":mean(toc,v_toc),
            "paired_qa_0_3":stats(paired),"paired_qa_0_1":stats(strict),
            "raw_code_area_m2":{k:hist(v,w) for k,v in arr.items()},
            "coverage_gate":"DIAGNOSTIC_COVERAGE_OK" if pct(paired,w,total)>=50 else "LOW_COVERAGE"}

def run(manifest,tile):
    import numpy as np
    import rasterio
    from rasterio.io import MemoryFile
    from shapely.geometry import box
    samples=[s for s in manifest["samples"] if s["tile"]==tile]
    if tile not in ROUTE.values() or len(samples)!=2 or {s["date"] for s in samples}!={"2026-12-07","2026-12-15"}:
        raise ValueError("invalid fixed campaign selection")
    http=HTTP();client=s3_client("official_default")
    if client is None:
        raise ValueError("missing S3 credentials")
    control=client.list_objects(Bucket="eodata",Prefix="Sentinel-2/",MaxKeys=1)
    if control.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200:
        raise ValueError("S3 control failed")
    boundaries={s:load_boundary(s) for s in SOURCES}
    report={"schema":"geo-obs-fsc-paired/0.1","executed_utc":now(),"github_commit":os.getenv("GITHUB_SHA"),
            "observation_class":"satellite_diagnostic_sample","is_synthetic":False,"ledger_eligible":False,
            "source_attribution":"Generated using European Union Copernicus Land Monitoring Service information, accessed through CDSE; adapted diagnostic statistics.",
            "scope":"Real OSM resort boundaries, not skiable piste polygons; same native pixels for pair, no independent forest stratification or ground truth.",
            "tile":tile,"products":[]}
    for sample in samples:
        row={"sample":sample,"status":"UNKNOWN","assets":{},"domains":{}}
        report["products"].append(row)
        try:
            if "_"+tile+"_" not in sample["name"] or "_FSC_020m_" not in sample["name"]:
                raise ValueError("manifest tile/product mismatch")
            pid=sample["id"];nodes=list_nodes(http,pid);path=product_s3path(http,pid,sample["name"])
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),ExitStack() as stack:
                datasets={};assets={}
                for role in ROLES_FSC:
                    candidates=[n for n in nodes if not n["children"] and suffix(n["path"][-1],ROLES["FSC"][role])]
                    if len(candidates)!=1:
                        raise ValueError("missing/ambiguous native role")
                    n=candidates[0]; asset=open_asset(http,pid,n,None,client,path);assets[role]=asset
                    if asset.mode=="BOUNDED_FULL_ASSET":
                        mem=stack.enter_context(MemoryFile(asset.reader.getvalue()));ds=stack.enter_context(mem.open())
                    else:
                        filename=role+".tif"
                        def opener(name,mode="rb",reader=asset.reader,expected=filename):
                            if str(name).split("/")[-1]!=expected or "w" in mode:
                                raise FileNotFoundError("no sidecar access")
                            reader.seek(0)
                            return reader
                        ds=stack.enter_context(rasterio.open(filename,opener=opener))
                    if ds.count!=1 or np.dtype(ds.dtypes[0])!=np.dtype("uint8"):
                        raise ValueError("unexpected native band")
                    datasets[role]=ds
                    row["assets"][role]={"path":n["path"],"dtype":ds.dtypes[0],"nodata":ds.nodata}
                base=datasets["snow_ground"]
                if any((d.crs,d.transform,d.width,d.height)!=(base.crs,base.transform,base.width,base.height) for d in datasets.values()):
                    raise ValueError("native grid mismatch")
                if base.crs is None or base.crs.to_epsg()!=32631:
                    raise ValueError("unexpected CRS")
                row["native_footprint"]={"crs":str(base.crs),"bounds":list(base.bounds),"shape":[base.height,base.width],"transform":list(base.transform)[:6]}
                hashes={role:{} for role in ROLES_FSC}
                for site,(geometry,source) in boundaries.items():
                    overlap=float(geometry.intersection(box(*base.bounds)).area)
                    if ROUTE[site]!=tile:
                        row["domains"][site]={"status":"NOT_PRIMARY_TILE","native_overlap_pct":100*overlap/geometry.area,"geometry":source}
                        continue
                    w,weights=area_weights(geometry,base,resolution=20)
                    if w is None:
                        row["domains"][site]={"status":"NO_INTERSECTION","geometry":source}
                        continue
                    arr={role:ds.read(1,window=w) for role,ds in datasets.items()}
                    for role,v in arr.items():
                        hashes[role][site]=sha(v.tobytes())
                    d=summarize(arr,weights,float(geometry.area));d["geometry"]=source
                    row["domains"][site]=d
                for role,a in assets.items():
                    row["assets"][role]["transfer_evidence"]=a.transfer_evidence(hashes[role])
            expected=[site for site,t in ROUTE.items() if t==tile]
            row["status"]="READ_DIAGNOSTIC" if all(row["domains"].get(s,{}).get("status")=="DIAGNOSTIC_ONLY" and math.isclose(row["domains"][s]["tile_coverage_pct"],100,abs_tol=.001) for s in expected) else "PARTIAL_FOOTPRINT"
        except Exception as e:
            row.update(status="ERROR",**safe_error(e))
    report.update(http_bytes_received=http.transferred,http_requests=http.requests)
    report["gate"]="COMPLETE_DIAGNOSTIC" if all(r["status"]=="READ_DIAGNOSTIC" for r in report["products"]) else "PARTIAL"
    return report

def self_test():
    import numpy as np
    from affine import Affine
    from rasterio.io import MemoryFile
    from shapely.geometry import box
    arr={k:np.array(v,dtype=np.uint8) for k,v in {
        "snow_ground":[[80,20],[100,205]],"snow_canopy":[[40,50],[255,10]],
        "ground_quality":[[0,2],[0,255]],"canopy_quality":[[1,0],[255,0]],"quality_flags":[[0,1],[0,255]]}.items()}
    w=np.array([[200,400],[400,400]],dtype=float)
    d=summarize(arr,w,1600)
    assert d["paired_qa_0_3"]["joint_area_m2"]==600
    assert abs(d["paired_qa_0_3"]["og_minus_toc_mean_pp"]-(-20/3))<1e-8
    assert d["paired_qa_0_1"]["og_minus_toc_mean_pp"]==40
    assert d["og_only_coverage_pct"]==25 and d["toc_only_coverage_pct"]==25
    arr["ground_quality"][:]=255
    assert summarize(arr,w,1600)["paired_qa_0_3"]["og_minus_toc_mean_pp"] is None
    with MemoryFile() as mem:
        with mem.open(driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:32631",transform=Affine(20,0,500000,0,-20,4700000)) as ds:
            _,weights=area_weights(box(500010,4699980,500040,4700000),ds,resolution=20)
            assert np.allclose(weights,[[200,400]])
    print("FSC paired native-pixel diagnostic self-test PASS")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path);parser.add_argument("--tile");parser.add_argument("--out",type=Path);parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test();return 0
    if not args.manifest or not args.out or not args.tile:
        parser.error("--manifest --tile --out required")
    raw=args.manifest.read_bytes()
    try:
        report=run(json.loads(raw),args.tile)
    except Exception as e:
        report={"schema":"geo-obs-fsc-paired/0.1","gate":"ERROR","ledger_eligible":False,**safe_error(e)}
    report["manifest_sha256"]=sha(raw);report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("FSC paired gate="+report["gate"])
    return 0 if report["gate"]=="COMPLETE_DIAGNOSTIC" else 2

if __name__=="__main__":
    raise SystemExit(main())
