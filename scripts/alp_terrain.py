#!/usr/bin/env python3
"""Experimental terrain profiles for OSM candidates, never lift clearance or ski directions."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from statistics import median

from alp_topology import coordinate
from geo05_relieve import DIRECCIONES, sx, radiacion_potencial


def sample_line(points, step=30):
    """Preserve vertices; subdivide each segment to <= step metres in projected CRS."""
    if not math.isfinite(step) or step <= 0 or len(points) < 2:
        raise ValueError("invalid line or step")
    out = [(0.0, *points[0])]
    distance = 0.0
    for (x, y), (a, b) in zip(points, points[1:]):
        length = math.hypot(a-x, b-y)
        if not length:
            continue
        n = math.ceil(length/step)
        for i in range(1, n+1):
            t = i/n
            out.append((distance+length*t, x+(a-x)*t, y+(b-y)*t))
        distance += length
    if not distance:
        raise ValueError("zero-length line")
    return out


def finite(v):
    return v if v is not None and math.isfinite(v) else None


def terrain_slope(z, x, y, step=30):
    """Horn slope and downslope aspect; no aspect on a flat cell."""
    vals = [finite(z(x+i*step, y+j*step)) for j in (1, 0, -1) for i in (-1, 0, 1)]
    if None in vals:
        return None, None
    a,b,c,d,_,f,g,h,i = vals
    dx = (c+2*f+i-a-2*d-g)/(8*step)
    dy = (a+2*b+c-g-2*h-i)/(8*step)
    slope = math.degrees(math.atan(math.hypot(dx, dy)))
    aspect = math.degrees(math.atan2(-dx, -dy)) % 360 if dx or dy else None
    return slope, aspect


def strict_horizon(z, x, y, z0, az):
    angle = 0.0
    theta = math.radians(az)
    for d in range(90, 5001, 90):
        v = finite(z(x+d*math.sin(theta), y+d*math.cos(theta)))
        if v is None:
            return None
        angle = max(angle, math.degrees(math.atan2(v-z0, d)))
    return angle


def profile(points, z, step=30, exposure=False, latitude=None):
    rows = []
    for distance, x, y in sample_line(points, step):
        height = finite(z(x,y))
        slope, aspect = terrain_slope(z,x,y) if height is not None else (None,None)
        row = dict(distance_m=distance, x=x, y=y, elevation_m=height,
                   slope_deg=slope, aspect_deg=aspect)
        if exposure:
            row["sx_deg"] = {k: sx(z,x,y,height,az) if height is not None else None
                             for k,az in DIRECCIONES.items()}
            row["direct_radiation_21dec_mj_m2"] = None
            if height is not None and slope is not None and latitude is not None:
                horizons = {k: strict_horizon(z,x,y,height,k+5) for k in range(0,360,10)}
                if None not in horizons.values():
                    row["direct_radiation_21dec_mj_m2"] = radiacion_potencial(
                        latitude, slope, aspect or 0, 355, lambda az: horizons[int(az%360)//10*10])
        rows.append(row)
    heights = [r["elevation_m"] for r in rows if r["elevation_m"] is not None]
    complete = len(heights) == len(rows)
    slopes = [r["slope_deg"] for r in rows if r["slope_deg"] is not None]
    return {"samples": rows, "length_projected_m": rows[-1]["distance_m"],
            "elevation_coverage": len(heights)/len(rows),
            "min_sampled_m": min(heights) if heights else None,
            "max_sampled_m": max(heights) if heights else None,
            "relief_range_m": max(heights)-min(heights) if complete else None,
            "endpoint_delta_m": heights[-1]-heights[0] if complete else None,
            "median_sampled_slope_deg": median(slopes) if slopes else None,
            "slope_coverage": len(slopes)/len(rows),
            "operational_direction": None, "lift_clearance_m": None}


def geometries(topology, capture):
    if topology.get("schema") != "alp-topology-candidates/1":
        raise ValueError("wrong topology schema")
    for way in topology["ways"]:
        yield "piste", way["osm_id"], [coordinate(p) for p in way["coordinates"]]
    response = capture["response"]
    if response.get("remark") or not isinstance(response.get("elements"), list):
        raise ValueError("invalid capture")
    for way in response["elements"]:
        if way.get("type") == "way" and way.get("tags", {}).get("aerialway"):
            yield "aerialway", f"way/{way['id']}", [
                coordinate([p["lon"],p["lat"]]) for p in way["geometry"]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("topology","capture","dem","out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--exposure", action="store_true")
    args = parser.parse_args(argv)
    import rasterio
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import calculate_default_transform, transform, Resampling
    from fetch_dem_pirineo import sha256
    topology = json.loads(args.topology.read_bytes())
    capture = json.loads(args.capture.read_bytes())
    results = []
    with rasterio.open(args.dem) as src:
        tr,w,h = calculate_default_transform(src.crs,"EPSG:32631",src.width,src.height,
                                              *src.bounds,resolution=30)
        with WarpedVRT(src, crs="EPSG:32631", transform=tr,width=w,height=h,
                       resampling=Resampling.bilinear, dtype="float32",nodata=float("nan")) as vrt:
            @lru_cache(maxsize=500000)
            def cell(row,col):
                if not (0 <= row < h and 0 <= col < w):
                    return None
                val = vrt.read(1,window=((row,row+1),(col,col+1)),masked=True)[0,0]
                return None if bool(getattr(val,"mask",False)) else finite(float(val))

            def z(x,y):
                return cell(*vrt.index(x,y))

            for kind,oid,coords in geometries(topology,capture):
                xs,ys = transform("EPSG:4326","EPSG:32631",*[list(v) for v in zip(*coords)])
                r = profile(list(zip(xs,ys)),z,exposure=args.exposure,
                            latitude=sum(p[1] for p in coords)/len(coords))
                results.append(dict(kind=kind,osm_id=oid,**r))
    result = {"schema":"alp-terrain/1","crs":"EPSG:32631","grid_m":30,"step_max_m":30,
              "dem_kind":"Copernicus GLO-30 DSM (caller-supplied; verify manifest)",
              "vertical_reference":"EGM2008 for authentic GLO-30",
              "source":{"topology_sha256":hashlib.sha256(args.topology.read_bytes()).hexdigest(),
                        "capture_sha256":hashlib.sha256(args.capture.read_bytes()).hexdigest(),
                        "dem_sha256":sha256(args.dem),"dem_file":args.dem.name},
              "operational_graph_ready":False,"profiles":results,
              "attribution":"© OpenStreetMap contributors (ODbL); produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
                            "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. "
                            "The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability "
                            "for any use of the Copernicus WorldDEM-30."}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"profiles":len(results),"complete":sum(r["elevation_coverage"]==1 for r in results),
                      "piste":sum(r["kind"]=="piste" for r in results),
                      "aerialway":sum(r["kind"]=="aerialway" for r in results)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
