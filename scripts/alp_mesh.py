#!/usr/bin/env python3
"""Build a display mesh from the verified two-tile DEM; no synthetic terrain."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mesh_grid(rows, stride=2):
    if not rows or not rows[0] or stride<1 or any(len(r)!=len(rows[0]) for r in rows):
        raise ValueError("invalid raster")
    ri=list(range(0,len(rows),stride))
    ci=list(range(0,len(rows[0]),stride))
    vals=[]
    for r in ri:
        for c in ci:
            v=float(rows[r][c])
            vals.append(round(v,2) if math.isfinite(v) else None)
    if not any(v is not None for v in vals):
        raise ValueError("empty mesh")
    return len(ci),len(ri),vals


def layers(terrain,exposure):
    if terrain.get("schema")!="alp-terrain/1" or exposure.get("schema")!="alp-exposure/1":
        raise ValueError("invalid physical data")
    index={(r["kind"],r["osm_id"]):r for r in exposure["profiles"]}
    if len(index)!=len(exposure["profiles"]):
        raise ValueError("duplicate exposure")
    paths=[]
    seen=set()
    for r in terrain["profiles"]:
        key=(r["kind"],r["osm_id"])
        if key in seen:
            raise ValueError("duplicate terrain")
        seen.add(key)
        e=index[key]
        if len(r["samples"])!=len(e["samples"]):
            raise ValueError("sample mismatch")
        if any(abs(a["distance_m"]-b["distance_m"])>1e-6 for a,b in zip(r["samples"],e["samples"])):
            raise ValueError("distance mismatch")
        paths.append({"kind":key[0],"id":key[1],
                      "samples":[[a["x"],a["y"],a["elevation_m"]] for a in r["samples"]],
                      "solar":[[b["direct"][d]["shaded_mj_m2"] for d in ("21dec","15feb","20mar")] for b in e["samples"]],
                      "sx":[b["sx_deg"] for b in e["samples"]]})
    if seen!=set(index):
        raise ValueError("incomplete exposure join")
    return paths


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("terrain","exposure","dem","east","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    import rasterio
    import numpy as np
    from affine import Affine
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import calculate_default_transform,Resampling
    t=json.loads(a.terrain.read_bytes())
    e=json.loads(a.exposure.read_bytes())
    hashes={k:digest(getattr(a,k)) for k in ("terrain","exposure","dem","east")}
    if e["source_sha256"]!={"terrain":hashes["terrain"],"dem_primary":hashes["dem"],"dem_east":hashes["east"]} or t["source"]["dem_sha256"]!=hashes["dem"]:
        raise ValueError("DEM/exposure lineage mismatch")
    paths=layers(t,e)
    points=[s for r in paths for s in r["samples"]]
    with rasterio.open(a.dem) as src,rasterio.open(a.east) as adj:
        if src.crs.to_epsg()!=4326 or adj.crs.to_epsg()!=4326:
            raise ValueError("unexpected DEM CRS")
        tr,_,_=calculate_default_transform(src.crs,"EPSG:32631",src.width,src.height,*src.bounds,resolution=30)
        inv=~tr
        coords=[inv*(x,y) for x,y,z in points]
        margin=math.ceil(1000/30)
        left=math.floor(min(x for x,y in coords))-margin
        top=math.floor(min(y for x,y in coords))-margin
        right=math.ceil(max(x for x,y in coords))+margin+1
        bottom=math.ceil(max(y for x,y in coords))+margin+1
        tr=tr*Affine.translation(left,top)
        opts=dict(crs="EPSG:32631",transform=tr,width=right-left,height=bottom-top,
                  resampling=Resampling.bilinear,dtype="float32",nodata=float("nan"))
        with WarpedVRT(src,**opts) as v1,WarpedVRT(adj,**opts) as v2:
            arr=v1.read(1,masked=True).filled(float("nan"))
            other=v2.read(1,masked=True).filled(float("nan"))
            fill=~np.isfinite(arr)&np.isfinite(other)
            arr[fill]=other[fill]
            nx,ny,z=mesh_grid(arr.tolist())
            ox,oy=v1.xy(0,0)
    out={"schema":"alp-mesh/1","crs":"EPSG:32631","source_sha256":hashes,
         "origin":[ox,oy],"step_m":60,"nx":nx,"ny":ny,"elevation_m":z,
         "paths":paths,"solar_dates":["21dec","15feb","20mar"],"sx_directions":list(range(16)),
         "operational_graph_ready":False,"note":"60 m display mesh from 30 m DSM; surface overlay, not cable elevation or routing."}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(out,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps({"mesh_columns":nx,"mesh_rows":ny,"vertices":len(z),"known_vertices":sum(v is not None for v in z),"paths":len(paths)}))


if __name__=="__main__":
    main()
