#!/usr/bin/env python3
"""Bounded native TCD/TCDCL window audit. No FSC join or physical validation."""
import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
from geo_obs_e1b_raster_probe import HTTP, s3_client, safe_error, list_nodes, product_s3path, open_asset, canonical, sha, now
from geo_obs_geo05_synthetic import SOURCES, load_boundary
from geo_obs_e1b_spatial import hist, quantile

MAX_WINDOW_CELLS=1500000
TILES={"E36N21":(3600000,2100000,3700000,2200000),
       "E36N22":(3600000,2200000,3700000,2300000)}

def weights_for(geom,ds):
    import numpy as np
    import shapely
    from shapely.geometry import box
    from rasterio.windows import Window, from_bounds
    t=ds.transform
    if ds.crs is None or ds.crs.to_epsg()!=3035 or (t.a,t.b,t.d,t.e)!=(10,0,0,-10):
        raise ValueError("unexpected TCD native grid")
    clipped=geom.intersection(box(*ds.bounds))
    if clipped.is_empty or clipped.area<=0:
        return None,None
    w=from_bounds(*clipped.bounds,transform=t)
    c0=max(0,math.floor(w.col_off));r0=max(0,math.floor(w.row_off))
    c1=min(ds.width,math.ceil(w.col_off+w.width));r1=min(ds.height,math.ceil(w.row_off+w.height))
    if c1<=c0 or r1<=r0 or (c1-c0)*(r1-r0)>MAX_WINDOW_CELLS:
        raise ValueError("invalid native window or cell budget")
    rr,cc=np.indices((r1-r0,c1-c0))
    left=t.c+(cc+c0)*10;top=t.f-(rr+r0)*10
    weights=shapely.area(shapely.intersection(shapely.box(left,top-10,left+10,top),clipped))
    if not math.isclose(float(weights.sum()),clipped.area,rel_tol=1e-8,abs_tol=1e-4):
        raise ValueError("area conservation failed")
    return Window(c0,r0,c1-c0,r1-r0),weights

def summarize(density,confidence,weights,total):
    import numpy as np
    if density.dtype!=np.uint8 or confidence.dtype!=np.uint8 or density.shape!=weights.shape or confidence.shape!=weights.shape:
        raise ValueError("unexpected native layer")
    covered=float(weights.sum())
    if covered<=0 or covered>total+max(1e-4,total*1e-8):
        raise ValueError("invalid covered area")
    valid=density<=100
    trees=valid&(density>0)
    # Confidence codes are kept native; no unverified scale or cutoff.
    candidate_numeric=trees&(confidence<=100)
    a=float(weights[valid].sum())
    def area(mask):
        return float(weights[mask].sum())
    return {"status":"DIAGNOSTIC_ONLY","ledger_eligible":False,"total_area_m2":total,
            "tile_area_m2":covered,"outside_tile_area_m2":max(0.,total-covered),
            "density_valid_area_m2":a,"density_valid_pct_full_domain":100*a/total,
            "density_mean_pct_on_valid_support":float(np.average(density[valid],weights=weights[valid])) if a else None,
            "density_strata_area_m2":{"open_0_10":area(valid&(density<10)),
                "mixed_10_40":area(valid&(density>=10)&(density<40)),
                "forested_40_90":area(valid&(density>=40)&(density<90)),
                "dense_90_100":area(valid&(density>=90))},
            "density_zero_area_m2":area(density==0),"density_raw_code_area_m2":hist(density,weights),
            "confidence_raw_code_area_m2":hist(confidence,weights),
            "tree_density_with_numeric_confidence_area_m2":area(candidate_numeric),
            "native_confidence_numeric_p50":quantile(confidence[candidate_numeric],weights[candidate_numeric],.5),
            "native_confidence_numeric_p90":quantile(confidence[candidate_numeric],weights[candidate_numeric],.9),
            "confidence_253_on_zero_density_area_m2":area((confidence==253)&(density==0)),
            "confidence_253_on_positive_density_area_m2":area((confidence==253)&trees),
            "confidence_255_on_valid_density_area_m2":area((confidence==255)&valid)}

def run(manifest,tile):
    import numpy as np
    import rasterio
    from rasterio.io import MemoryFile
    from shapely import segmentize
    from shapely.ops import transform as transform_geom
    from pyproj import Transformer
    if tile not in TILES or manifest["reference_year"]!=2024 or manifest["version"]!="V01_R00":
        raise ValueError("unexpected pinned vintage or tile")
    pair=manifest["tiles"][tile]
    if set(pair)!={"density","confidence"}:
        raise ValueError("exact role pair required")
    report={"schema":"geo-obs-tcd-native/0.1","executed_utc":now(),"commit":os.getenv("GITHUB_SHA"),
            "observation_class":"satellite_diagnostic_sample","ledger_eligible":False,"is_synthetic":False,
            "reference_year":2024,"tile":tile,"products":pair,"assets":{},"domains":{},
            "attribution":"European Union Copernicus Land Monitoring Service (CLMS), accessed through CDSE",
            "scope":"Native TCD diagnostics, exact planar overlap in EPSG:3035 with densified transformed OSM resort boundaries. No FSC join, no confidence cutoff, no ground truth."}
    http=HTTP();client=s3_client("official_default")
    if client is None:
        raise ValueError("S3 credentials absent")
    control=client.list_objects(Bucket="eodata",Prefix="CLMS/",MaxKeys=1)
    if control.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200:
        raise ValueError("S3 control failed")
    try:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),ExitStack() as stack:
            datasets={};assets={}
            for role,s in pair.items():
                expected="TCD" if role=="density" else "TCDCL"
                if s["name"]!=f"CLMS_HRLVLCC_{expected}_S2024_R10m_{tile}_03035_V01_R00":
                    raise ValueError("manifest identity mismatch")
                nodes=list_nodes(http,s["id"]);path=product_s3path(http,s["id"],s["name"])
                tiffs=[n for n in nodes if not n["children"] and n["path"][-1].lower().endswith((".tif",".tiff"))]
                report["assets"][role]={"tiff_inventory":[{"path":n["path"],"size":n["size"]} for n in tiffs]}
                if len(tiffs)!=1:
                    raise ValueError("ambiguous native TIFF")
                n=tiffs[0]
                # The single raster is only accepted under the exact pinned product root.
                asset=open_asset(http,s["id"],n,None,client,path);assets[role]=asset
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
                if ds.count!=1 or np.dtype(ds.dtypes[0])!=np.dtype("uint8") or ds.crs is None or ds.crs.to_epsg()!=3035:
                    raise ValueError("unexpected native data type or CRS")
                if ds.res!=(10.,10.) or tuple(ds.bounds)!=TILES[tile]:
                    raise ValueError("native extent differs from expected EEA tile")
                datasets[role]=ds
                report["assets"][role].update(dtype=ds.dtypes[0],nodata=ds.nodata,shape=[ds.height,ds.width],crs=str(ds.crs),
                     bounds=list(ds.bounds),transform=list(ds.transform)[:6],block_shapes=ds.block_shapes)
            base=datasets["density"];q=datasets["confidence"]
            if (base.crs,base.transform,base.shape)!=(q.crs,q.transform,q.shape):
                raise ValueError("density confidence grid mismatch")
            convert=Transformer.from_crs(32631,3035,always_xy=True).transform
            hashes={role:{} for role in assets}
            for site in SOURCES:
                g,source=load_boundary(site)
                projected=transform_geom(convert,segmentize(g,10))
                if not projected.is_valid:
                    raise ValueError("invalid transformed boundary")
                w,weights=weights_for(projected,base)
                if w is None:
                    report["domains"][site]={"status":"NO_INTERSECTION","geometry":source,"total_area_m2":float(projected.area)}
                    continue
                arr={role:ds.read(1,window=w) for role,ds in datasets.items()}
                for role,a in arr.items():
                    hashes[role][site]=sha(a.tobytes())
                result=summarize(arr["density"],arr["confidence"],weights,float(projected.area))
                result.update(geometry=source,window=[int(w.col_off),int(w.row_off),int(w.width),int(w.height)])
                report["domains"][site]=result
            for role,a in assets.items():
                report["assets"][role]["transfer_evidence"]=a.transfer_evidence(hashes[role])
        report["gate"]="NATIVE_DIAGNOSTIC_READ" if any(r["status"]=="DIAGNOSTIC_ONLY" for r in report["domains"].values()) else "NO_INTERSECTION"
    except Exception as e:
        report.update(gate="ERROR",**safe_error(e))
    report.update(http_bytes_received=http.transferred,http_requests=http.requests)
    return report

def self_test():
    import numpy as np
    from affine import Affine
    from rasterio.io import MemoryFile
    from shapely.geometry import box
    d=np.array([[0,40],[90,255]],dtype=np.uint8)
    q=np.array([[253,12],[25,255]],dtype=np.uint8)
    r=summarize(d,q,np.full((2,2),100.),400.)
    assert r["density_valid_area_m2"]==300 and r["density_strata_area_m2"]["dense_90_100"]==100
    assert r["confidence_253_on_zero_density_area_m2"]==100
    assert r["tree_density_with_numeric_confidence_area_m2"]==200
    assert r["native_confidence_numeric_p50"]==12
    with MemoryFile() as mem:
        with mem.open(driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:3035",transform=Affine(10,0,3600000,0,-10,2200000)) as ds:
            _,w=weights_for(box(3600005,2199990,3600020,2200000),ds)
            assert np.allclose(w,[[50.,100.]])
    print("TCD native-grid area/code tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true");p.add_argument("--manifest",type=Path);p.add_argument("--tile");p.add_argument("--out",type=Path)
    args=p.parse_args()
    if args.self_test:
        self_test();return 0
    if not args.manifest or not args.tile or not args.out:
        p.error("--manifest --tile --out required")
    raw=args.manifest.read_bytes()
    try:
        report=run(json.loads(raw),args.tile)
    except Exception as e:
        report={"schema":"geo-obs-tcd-native/0.1","gate":"ERROR","ledger_eligible":False,**safe_error(e)}
    report["manifest_sha256"]=sha(raw);report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("TCD native gate="+report["gate"])
    return 0 if report["gate"] in ("NATIVE_DIAGNOSTIC_READ","NO_INTERSECTION") else 2
if __name__=="__main__":
    raise SystemExit(main())
