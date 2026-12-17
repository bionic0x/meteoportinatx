#!/usr/bin/env python3
"""H6: extend the original DEM grid eastward; preserve missing cells and lineage."""
import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from alp_exposure import DEM_SHA, build, point, grid_bearing
from alp_terrain import finite
from fetch_dem_pirineo import sha256


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("terrain","dem","east","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    import rasterio
    import numpy as np
    from affine import Affine
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import calculate_default_transform,transform,Resampling
    raw=a.terrain.read_bytes()
    terrain=json.loads(raw)
    primary=sha256(a.dem)
    east=sha256(a.east)
    if primary!=DEM_SHA or terrain["source"]["dem_sha256"]!=primary:
        raise ValueError("primary DEM lineage mismatch")
    points=[(s["x"],s["y"]) for r in terrain["profiles"] for s in r["samples"]]
    with rasterio.open(a.dem) as src,rasterio.open(a.east) as adj:
        if src.crs.to_epsg()!=4326 or adj.crs.to_epsg()!=4326 or not 1.99<adj.bounds.left<2.01 or not 41.99<adj.bounds.bottom<42.01:
            raise ValueError("unexpected adjacent tile")
        tr,_,_=calculate_default_transform(src.crs,"EPSG:32631",src.width,src.height,*src.bounds,resolution=30)
        inv=~tr
        coords=[inv*(x,y) for x,y in points]
        margin=math.ceil(5100/30)
        left=math.floor(min(x for x,y in coords))-margin
        top=math.floor(min(y for x,y in coords))-margin
        right=math.ceil(max(x for x,y in coords))+margin+1
        bottom=math.ceil(max(y for x,y in coords))+margin+1
        tr=tr*Affine.translation(left,top)
        w,h=right-left,bottom-top
        opts=dict(crs="EPSG:32631",transform=tr,width=w,height=h,resampling=Resampling.bilinear,dtype="float32",nodata=float("nan"))
        with WarpedVRT(src,**opts) as v1,WarpedVRT(adj,**opts) as v2:
            arr=v1.read(1,masked=True).filled(float("nan"))
            other=v2.read(1,masked=True).filled(float("nan"))
            fill=~np.isfinite(arr)&np.isfinite(other)
            arr[fill]=other[fill]
            inv=~tr
            def z(x,y):
                col,row=inv*(x,y)
                col,row=math.floor(col),math.floor(row)
                return finite(float(arr[row,col])) if 0<=row<h and 0<=col<w else None

            @lru_cache(maxsize=20000)
            def cell(row,col):
                x,y=v1.xy(row,col)
                lon,lat=transform("EPSG:32631","EPSG:4326",[x],[y])
                xx,yy=transform("EPSG:4326","EPSG:32631",[lon[0],lon[0]],[lat[0],lat[0]+0.001])
                return point(z,x,y,lat[0],grid_bearing(xx[1]-xx[0],yy[1]-yy[0]))
            result=build(terrain,lambda x,y:cell(*v1.index(x,y)))
    result["source_sha256"]={"terrain":hashlib.sha256(raw).hexdigest(),"dem_primary":primary,"dem_east":east}
    result["mosaic"]={"policy":"primary priority, east fills only missing cells","filled_cells":int(fill.sum()),"width":w,"height":h}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps({"profiles":len(result["profiles"]),"complete_horizon_profiles":sum(r["horizon_complete_fraction"]==1 for r in result["profiles"]),
                      "complete_sx_profiles":sum(all(s["coverage"]==1 for s in r["sx_summary"]) for r in result["profiles"]),"mosaic":result["mosaic"]}))


if __name__=="__main__":
    main()
