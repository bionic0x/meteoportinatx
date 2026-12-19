#!/usr/bin/env python3
"""Frozen Grandvalira terrain horizons from the native GLO-30 DSM, research only."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

R=6371000.
AZ=tuple(range(0,360,5))
RADII=(5000,10000)
TILE_SHA="dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad"
CSV_BLOB="9697ba1f1ec7fd827e23e1fe4fc6991870b524b1"


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def horizon(z0, distances, heights, radius):
    """Missing any sampled elevation invalidates that directional radius."""
    if len(distances)!=len(heights) or not math.isfinite(z0):
        raise ValueError("Invalid ray")
    selected=[(d,z) for d,z in zip(distances,heights) if d<=radius]
    if not selected or any(z is None or not math.isfinite(z) for d,z in selected):
        return None
    return max(0.,max(math.degrees(math.atan2(z-z0-d*d/(2*R),d)) for d,z in selected))


def sky_view_horizontal(angles):
    if len(angles)!=len(AZ) or any(x is None for x in angles):
        return None
    return statistics.mean(math.cos(math.radians(x))**2 for x in angles)


def summarize(rows):
    out={}
    for radius in RADII:
        rr=[r["radii"][str(radius)] for r in rows]
        known=[x["sky_view_horizontal"] for x in rr if x["sky_view_horizontal"] is not None]
        out[str(radius)]={"complete_assets":len(known),"total_assets":len(rows),
                         "known_rays":sum(sum(a is not None for a in x["horizon_deg"]) for x in rr),
                         "expected_rays":len(rows)*len(AZ),
                         "svf_min":min(known,default=None),"svf_median":statistics.median(known) if known else None,
                         "svf_max":max(known,default=None)}
    paired=[(r["radii"]["5000"]["sky_view_horizontal"],r["radii"]["10000"]["sky_view_horizontal"]) for r in rows]
    delta=[a-b for a,b in paired if a is not None and b is not None]
    if any(d<-1e-10 for d in delta):
        raise ValueError("Larger radius increased sky view")
    out["radius_sensitivity"]={"paired_assets":len(delta),"median_svf_reduction":statistics.median(delta) if delta else None,
                               "max_svf_reduction":max(delta,default=None)}
    return out


def evaluate(dem, terrain):
    import numpy as np
    import rasterio
    if sha(dem)!=TILE_SHA:
        raise ValueError("Unexpected DEM digest")
    raw=terrain.read_bytes()
    if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=CSV_BLOB:
        raise ValueError("Unexpected terrain inventory")
    assets=list(csv.DictReader(raw.decode("utf-8").splitlines()))
    if len(assets)!=573 or len({a["osm_id"] for a in assets})!=573:
        raise ValueError("Unexpected cannon count")
    # Sample the original raster, no upsampling or inferred missing data.
    distances=np.array(sorted(set(range(30,1001,30))|set(range(1080,10001,90))|{5000,10000}),dtype=float)
    az=np.radians(np.array(AZ))[:,None]
    delta=distances[None,:]/R
    rows=[]
    with rasterio.open(dem) as ds:
        if ds.crs.to_epsg()!=4326 or ds.transform.b!=0 or ds.transform.d!=0:
            raise ValueError("Expected north-up geographic DSM")
        data=ds.read(1,masked=True)
        inv=~ds.transform
        def sample(lon,lat):
            cc,rr=inv*(lon,lat)
            rr=np.floor(rr).astype(int);cc=np.floor(cc).astype(int)
            inside=(rr>=0)&(cc>=0)&(rr<ds.height)&(cc<ds.width)
            out=np.full(np.shape(rr),np.nan)
            out[inside]=data[rr[inside],cc[inside]].astype(float).filled(np.nan)
            return out
        for a in assets:
            lat,lon=map(float,(a["lat"],a["lon"]))
            p,l=map(math.radians,(lat,lon))
            target_lat=np.arcsin(np.sin(p)*np.cos(delta)+np.cos(p)*np.sin(delta)*np.cos(az))
            target_lon=l+np.arctan2(np.sin(az)*np.sin(delta)*np.cos(p),np.cos(delta)-np.sin(p)*np.sin(target_lat))
            z0=float(sample(np.array([lon]),np.array([lat]))[0])
            vals=sample(np.degrees(target_lon),np.degrees(target_lat))
            result={"osm_id":a["osm_id"],"lat":lat,"lon":lon,
                    "native_dsm_z_m":z0 if math.isfinite(z0) else None,
                    "archived_relief_z_m":float(a["dem_z"]),"radii":{}}
            for radius in RADII:
                if math.isfinite(z0):
                    angles=[horizon(z0,distances.tolist(),z.tolist(),radius) for z in vals]
                else:
                    angles=[None]*len(AZ)
                result["radii"][str(radius)]={"horizon_deg":angles,"sky_view_horizontal":sky_view_horizontal(angles)}
            rows.append(result)
    return {"schema":"geo05-grandvalira-horizon/1","operational":False,
            "source_sha256":{"dem":TILE_SHA,"terrain":sha(terrain)},
            "azimuth_deg":AZ,"radii_m":RADII,"radial_distances_m":distances.tolist(),
            "summary":summarize(rows),"assets":rows,
            "limitations":["Native DSM nearest-cell samples, 5-degree rays, not a continuous horizon",
                           "30 m near / 90 m far; horizon bounded by selected radius",
                           "Spherical distance and curvature, no atmospheric refraction",
                           "Missing ray data remains null; horizontal isotropic sky-view proxy only",
                           "No slope irradiance or melt estimate"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("dem","terrain","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    out=evaluate(a.dem,a.terrain)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(out,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps(out["summary"]))


if __name__=="__main__":
    main()
