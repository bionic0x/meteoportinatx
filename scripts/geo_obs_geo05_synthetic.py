#!/usr/bin/env python3
"""Real GEO-05 resort boundaries + synthetic raster only. No piste polygons fabricated."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

from geo_obs_spatial_extractor import extract_synthetic, MAX_CELLS

SOURCES={
    "masella":"a3103c0092aa506a6447caf480b9cc8ca6f2e543",
    "la-molina":"cdb3c4cfc1035d12b3d4099c272229ceef375384",
    "grandvalira":"36b6df6bde2cdbf3bf6f1865224ef3622a4e7e62",
}
BASE=Path("docs/datos/innivacion/osm")
PATTERNS={"WSM":[110,125,200,220,240,255],"SSC":[110,115,120,200,220,205,255],
          "FSCOG":[0,25,50,75,100,205,255]}

def load_boundary(site):
    from shapely.geometry import shape
    from shapely.ops import transform
    from pyproj import Transformer
    path=BASE/(site+".geojson")
    raw=path.read_bytes()
    blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
    if blob!=SOURCES[site]:
        raise ValueError(f"{site}: geometry blob changed")
    g=json.loads(raw)
    features=g["features"]
    candidates=[f for f in features if f["properties"].get("capa")=="limite" and f["geometry"]["type"] in ("Polygon","MultiPolygon")]
    if len(candidates)!=1:
        raise ValueError("ambiguous resort boundary")
    f=candidates[0]
    wgs=shape(f["geometry"])
    if not wgs.is_valid or wgs.is_empty:
        raise ValueError("invalid native boundary")
    projected=transform(Transformer.from_crs("EPSG:4326","EPSG:32631",always_xy=True).transform,wgs)
    if not projected.is_valid:
        raise ValueError("invalid projected geometry")
    return projected,{"source_path":str(path),"git_blob_sha1":blob,"sha256_source":hashlib.sha256(raw).hexdigest(),
                     "osm_id":f["properties"].get("osm_id"),"geometry_level":"resort_boundary",
                     "piste_lines":sum(x["geometry"]["type"]=="LineString" and x["properties"].get("capa")=="pista" for x in features)}

def run():
    import numpy as np
    from affine import Affine
    results=[]
    for site in SOURCES:
        geometry,source=load_boundary(site)
        for layer,res in (("WSM",60),("SSC",60),("FSCOG",20)):
            xmin,ymin,xmax,ymax=geometry.bounds
            left=math.floor(xmin/res)*res;top=math.ceil(ymax/res)*res
            width=math.ceil((xmax-left)/res);height=math.ceil((top-ymin)/res)
            if width*height>MAX_CELLS:
                results.append({"site":site,"layer":layer,"observation_class":"synthetic_test","is_synthetic":True,
                                "ledger_eligible":False,"status":"GRID_BUDGET_EXCEEDED","cells":width*height,"source":source})
                continue
            idx=np.indices((height,width))
            pattern=np.array(PATTERNS[layer],dtype=np.uint8)
            grid=pattern[(idx[0]+3*idx[1])%len(pattern)]
            started=time.perf_counter()
            result=extract_synthetic(grid,Affine(res,0,left,0,-res,top),"EPSG:32631",geometry,"EPSG:32631",
                       layer=layer,qc_valid=np.ones(grid.shape,dtype=bool),fixture_id=f"synthetic:geo05:{site}:{layer}")
            results.append({"site":site,"layer":layer,"status":"SYNTHETIC_EXTRACTED","source":source,
                            "elapsed_ms":round((time.perf_counter()-started)*1000,3),
                            "grid_cells":width*height,"native_resolution_m":res,"receipt":result})
    report={"schema":"geo-obs-geo05-synthetic/0.1","observation_class":"synthetic_test","is_synthetic":True,
            "ledger_eligible":False,"physical_validation":False,
            "geometry_warning":"OSM resort boundaries, not skiable area or piste surfaces; mask percentages are synthetic.",
            "results":results}
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    report=run()
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    for r in report["results"]:
        print(r["site"],r["layer"],r["status"],r.get("elapsed_ms"))
    # Require both 60m SAR fixtures for each resort; 20m budget skips are visible.
    return 0 if all(r["status"]=="SYNTHETIC_EXTRACTED" for r in report["results"] if r["layer"] in ("WSM","SSC")) else 2

if __name__=="__main__":
    raise SystemExit(main())
