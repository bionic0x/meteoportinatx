"""Sparse LiDAR cross-sections at prespecified distances, not raster statistics."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
from urllib.error import HTTPError,URLError

from xema_icgc_wms_witness import STATIONS, LAYERS, fetch, point_params, capabilities
from arome_xema_multicell import distance

RADIUS=6371008.8
SCALES=(100,500)
BEARINGS={"N":0,"E":90,"S":180,"W":270}
CRS="urn:ogc:def:crs:OGC:1.3:CRS84"

def destination(lat,lon,bearing,meters):
    p,l,a=map(math.radians,(lat,lon,bearing));d=meters/RADIUS
    q=math.asin(math.sin(p)*math.cos(d)+math.cos(p)*math.sin(d)*math.cos(a))
    x=l+math.atan2(math.sin(a)*math.sin(d)*math.cos(p),math.cos(d)-math.sin(p)*math.sin(q))
    return math.degrees(q),(math.degrees(x)+180)%360-180

def sample(raw,lat,lon,layer):
    d=json.loads(raw)
    if d.get("type")!="FeatureCollection" or d.get("name")!=layer or d.get("crs",{}).get("properties",{}).get("name")!=CRS or len(d.get("features",[]))!=1:raise ValueError("schema")
    f=d["features"][0]
    if f["geometry"]["type"]!="Point" or len(f["geometry"]["coordinates"])!=2:raise ValueError("geometry")
    x,y=map(float,f["geometry"]["coordinates"]);v=float(f["properties"]["Elevació"])
    if not all(math.isfinite(a) for a in (x,y,v)) or not -100<v<3500 or distance((lat,lon),(y,x))>5:raise ValueError("sample QC")
    return {"sample_lat":y,"sample_lon":x,"elevation_m":v}

def describe(rows):
    if len(rows)!=4 or {r["direction"] for r in rows}!=set(BEARINGS) or any(r["state"]!="VALID" for r in rows):return {"state":"UNKNOWN"}
    p={r["direction"]:r for r in rows};v=[r["elevation_m"] for r in rows]
    def gradient(a,b):
        aa,bb=p[a],p[b]
        d=distance((aa["sample_lat"],aa["sample_lon"]),(bb["sample_lat"],bb["sample_lon"]))
        if d<=0:raise ValueError("duplicate sampled coordinates")
        return (aa["elevation_m"]-bb["elevation_m"])/d
    dx=gradient("E","W");dy=gradient("N","S")
    return {"state":"VALID","sample_min_m":min(v),"sample_max_m":max(v),"sample_range_m":max(v)-min(v),"sample_median_m":median(v),
            "east_gradient":dx,"north_gradient":dy,"cross_section_slope_deg":math.degrees(math.atan(math.hypot(dx,dy)))}

def replay(out):
    out.mkdir(parents=True,exist_ok=False)
    layer=LAYERS["lidar50cm"];raw,info=fetch({"SERVICE":"WMS","VERSION":"1.3.0","REQUEST":"GetCapabilities"})
    (out/"capabilities.xml").write_bytes(raw)
    choices,layers,_=capabilities(raw)
    if "application/json" not in choices or not all(layers.get(layer,{}).get(k) is True for k in ("queryable","epsg4326")):raise ValueError("unsupported layer")
    rows=[];stats=[]
    for sid,st in sorted(STATIONS.items()):
        for scale in SCALES:
            sub=[]
            for name,bearing in BEARINGS.items():
                lat,lon=destination(st["lat"],st["lon"],bearing,scale)
                r={"station":sid,"distance_requested_m":scale,"direction":name,"lat":lat,"lon":lon,"state":"UNKNOWN"}
                try:
                    raw,meta=fetch(point_params(lat,lon,layer,"application/json"));filename=f"{sid}-{scale}-{name}.json"
                    (out/filename).write_bytes(raw);r.update({"filename":filename,"response":meta})
                    r.update(sample(raw,lat,lon,layer));r["state"]="VALID"
                except (HTTPError,URLError,TimeoutError,ValueError,KeyError,TypeError) as exc:r["reason"]=type(exc).__name__
                sub.append(r);rows.append(r)
            stats.append({"station":sid,"radius_m":scale,**describe(sub)})
    d={"schema":"xema-lidar-sparse-cross-sections/1","layer":layer,"capabilities":info,"rows":rows,"summaries":stats,
       "expected":32,"valid":sum(r["state"]=="VALID" for r in rows),"raster_statistics_verified":False,"calibrated":False,
       "note":"Four cardinal samples per ring. Cross-section slope is a central-difference estimate at the stated scale; not a local pixel slope or distribution of entire model cell. No forecast adjustment."}
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(out/"receipt.json").write_text(raw)
    print(json.dumps({"valid":d["valid"],"summaries":stats,"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return d

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);replay(p.parse_args().out)
