#!/usr/bin/env python3
"""Terrain-only exposure and clear-sky direct radiation on frozen ALP profiles."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from statistics import median

from alp_terrain import finite, terrain_slope
from geo05_relieve import sx, radiacion_potencial

DIRECTIONS = tuple(i*22.5 for i in range(16))
DATES = {"21dec":355, "15feb":46, "20mar":79}
DEM_SHA = "dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad"


def horizon(z,x,y,height,az,step=90,dmax=5000):
    """Sample exact outer radius too; missing ray cells invalidate this azimuth."""
    angle=0.0
    a=math.radians(az)
    distances=list(range(step,dmax,step))+[dmax]
    for d in distances:
        v=finite(z(x+d*math.sin(a),y+d*math.cos(a)))
        if v is None:
            return None
        angle=max(angle,math.degrees(math.atan2(v-height,d)))
    return angle


def grid_bearing(dx,dy):
    if not math.isfinite(dx) or not math.isfinite(dy) or not math.hypot(dx,dy):
        raise ValueError("invalid true north vector")
    return math.degrees(math.atan2(dx,dy))


def horizon_at(values,az):
    """Linear circular interpolation between sampled bearings, no gap filling."""
    a=(az%360)/10
    lo=int(a)
    frac=a-lo
    v=values[lo]
    if frac==0:
        return v
    w=values[(lo+1)%36]
    return None if v is None or w is None else v*(1-frac)+w*frac


def point(z,x,y,latitude,north_grid):
    h=finite(z(x,y))
    slope,aspect=terrain_slope(z,x,y) if h is not None else (None,None)
    sx_values=[sx(z,x,y,h,(a+north_grid)%360) if h is not None else None
               for a in DIRECTIONS]
    horizon_values=[horizon(z,x,y,h,(a+north_grid)%360) if h is not None else None
                    for a in range(0,360,10)]
    result={"sx_deg":sx_values,"horizon_deg":horizon_values,
            "slope_deg":slope,"aspect_true_deg":None if aspect is None else (aspect-north_grid)%360,
            "true_north_grid_deg":north_grid,"direct":{}}
    for key,day in DATES.items():
        clear=shaded=None
        if slope is not None:
            true_aspect=result["aspect_true_deg"] or 0
            clear=radiacion_potencial(latitude,slope,true_aspect,day)
            if None not in horizon_values:
                shaded=radiacion_potencial(latitude,slope,true_aspect,day,
                                           lambda a:horizon_at(horizon_values,a))
        result["direct"][key]={"unshaded_mj_m2":clear,"shaded_mj_m2":shaded,
                               "fraction":None if shaded is None or not clear else min(1,shaded/clear)}
    return result


def stats(values):
    known=[v for v in values if v is not None]
    return {"sample_count":len(values),"known_count":len(known),
            "coverage":len(known)/len(values) if values else 0,
            "median":median(known) if known else None,
            "min":min(known) if known else None,"max":max(known) if known else None}


def build(terrain,get_point):
    if terrain.get("schema")!="alp-terrain/1" or terrain.get("crs")!="EPSG:32631":
        raise ValueError("wrong terrain input")
    rows=[]
    seen=set()
    for r in terrain["profiles"]:
        key=(r["kind"],r["osm_id"])
        if key in seen:
            raise ValueError("duplicate geometry")
        seen.add(key)
        samples=[]
        for s in r["samples"]:
            p=get_point(s["x"],s["y"])
            samples.append({"distance_m":s["distance_m"],**p})
        rows.append({"kind":key[0],"osm_id":key[1],"samples":samples,
                     "sx_summary":[stats([p["sx_deg"][i] for p in samples]) for i in range(16)],
                     "horizon_complete_fraction":sum(None not in p["horizon_deg"] for p in samples)/len(samples),
                     "direct_summary":{k:stats([p["direct"][k]["shaded_mj_m2"] for p in samples]) for k in DATES},
                     "actual_wind_factor":None,"actual_net_radiation":None})
    return {"schema":"alp-exposure/1","north_reference":"true north, corrected to UTM31N per cell",
            "sx_directions_from_deg":DIRECTIONS,"horizon_directions_deg":list(range(0,360,10)),
            "day_of_year_nonleap":DATES,"sx_radius_m":300,"sx_step_m":30,
            "horizon_radius_m":5000,"horizon_step_m":90,"solar_step_min":10,
            "clear_sky_tau":0.75,"surface":"DSM pixel center, nearest cell; sample statistics not length weighted",
            "profiles":rows,"operational_graph_ready":False,
            "warning":"Geometric shelter and modeled direct shortwave, not measured wind, melt, or closure."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("terrain","dem","out"):
        parser.add_argument("--"+k,type=Path,required=True)
    args=parser.parse_args()
    from fetch_dem_pirineo import sha256
    import rasterio
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import calculate_default_transform,transform,Resampling
    raw=args.terrain.read_bytes()
    terrain=json.loads(raw)
    dem_hash=sha256(args.dem)
    if dem_hash!=DEM_SHA or dem_hash!=terrain["source"]["dem_sha256"]:
        raise ValueError("frozen DEM hash mismatch")
    with rasterio.open(args.dem) as src:
        tr,w,h=calculate_default_transform(src.crs,"EPSG:32631",src.width,src.height,
                                           *src.bounds,resolution=30)
        with WarpedVRT(src,crs="EPSG:32631",transform=tr,width=w,height=h,
                       resampling=Resampling.bilinear,dtype="float32",nodata=float("nan")) as vrt:
            # One in-memory band avoids millions of tiny raster reads.
            arr=vrt.read(1,masked=True).filled(float("nan"))
            inv=~vrt.transform
            def z(x,y):
                col,row=inv*(x,y)
                col,row=math.floor(col),math.floor(row)
                return finite(float(arr[row,col])) if 0<=row<h and 0<=col<w else None

            @lru_cache(maxsize=20000)
            def cell(row,col):
                x,y=vrt.xy(row,col)
                lon,lat=transform("EPSG:32631","EPSG:4326",[x],[y])
                xx,yy=transform("EPSG:4326","EPSG:32631",[lon[0],lon[0]],[lat[0],lat[0]+0.001])
                north=grid_bearing(xx[1]-xx[0],yy[1]-yy[0])
                return point(z,x,y,lat[0],north)

            result=build(terrain,lambda x,y:cell(*vrt.index(x,y)))
    result["source_sha256"]={"terrain":hashlib.sha256(raw).hexdigest(),"dem":dem_hash}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    rows=result["profiles"]
    print(json.dumps({"profiles":len(rows),"samples":sum(len(r["samples"]) for r in rows),
                      "complete_horizon_profiles":sum(r["horizon_complete_fraction"]==1 for r in rows),
                      "complete_sx_profiles":sum(all(s["coverage"]==1 for s in r["sx_summary"]) for r in rows),
                      "complete_radiation_profiles":{k:sum(r["direct_summary"][k]["coverage"]==1 for r in rows) for k in DATES}}))


if __name__=="__main__":
    main()
