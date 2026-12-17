#!/usr/bin/env python3
"""ALP-06: geometric wind-component sensitivity, not lift closure predictions."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


def number(v, name, maximum=None):
    if (type(v) not in (int,float) or not math.isfinite(v) or v<0
            or (maximum is not None and v>maximum)):
        raise ValueError(f"invalid {name}")
    return v


def components(speed, wind_from_deg, axis_deg):
    """Absolute horizontal components; all angles must share the same north reference."""
    number(speed,"wind speed")
    number(wind_from_deg,"wind direction",360)
    number(axis_deg,"axis direction",360)
    angle=math.radians(wind_from_deg-axis_deg)
    return abs(speed*math.cos(angle)),abs(speed*math.sin(angle))


def axes(samples):
    """UTM grid-north bearings of nonzero segments; never assume travel direction."""
    result=[]
    for a,b in zip(samples,samples[1:]):
        dx,dy=b["x"]-a["x"],b["y"]-a["y"]
        if not math.isfinite(dx) or not math.isfinite(dy):
            raise ValueError("invalid geometry")
        length=math.hypot(dx,dy)
        if length>0:
            result.append((math.degrees(math.atan2(dx,dy))%360,length))
    if not result:
        raise ValueError("empty geometry")
    return result


def sensitivity(samples, gust, direction):
    """Uniform hypothetical gust; component maxima may occur on different segments."""
    segments=axes(samples)
    vals=[components(gust,direction,axis) for axis,_ in segments]
    length=sum(d for _,d in segments)
    return {"gust_kmh":gust,"wind_from_grid_deg":direction,
            "max_along_kmh":round(max(v[0] for v in vals),3),
            "max_cross_kmh":round(max(v[1] for v in vals),3),
            "mean_abs_cross_kmh":round(sum(v[1]*d for v,(_,d) in zip(vals,segments))/length,3)}


def build(terrain,crosswalk,gusts,directions):
    if terrain.get("schema")!="alp-terrain/1" or terrain.get("crs")!="EPSG:32631":
        raise ValueError("UTM terrain required")
    if crosswalk.get("schema")!="alp-lift-crosswalk/1":
        raise ValueError("invalid crosswalk")
    if terrain.get("source",{}).get("capture_sha256")!=crosswalk.get("source",{}).get("capture_sha256"):
        raise ValueError("capture hashes differ")
    if not terrain.get("source",{}).get("capture_sha256"):
        raise ValueError("capture hash required")
    if not gusts or not directions:
        raise ValueError("scenario grid required")
    owners={}
    for r in crosswalk["results"]:
        for oid in r["candidate_ids"]:
            owners.setdefault(oid,[]).append({"lift_id":r["lift_id"],"status":r["status"],
                                               "reviewed":r["reviewed"]})
    rows=[]
    seen=set()
    for r in terrain["profiles"]:
        if r["kind"]!="aerialway":
            continue
        oid=r["osm_id"]
        if oid in seen:
            raise ValueError("duplicate aerialway")
        seen.add(oid)
        samples=r["samples"]
        seg=axes(samples)
        # Axial mean is doubled-angle; undirected bearing modulo 180 degrees.
        s=sum(d*math.sin(math.radians(2*a)) for a,d in seg)
        c=sum(d*math.cos(math.radians(2*a)) for a,d in seg)
        total=sum(d for _,d in seg)
        axial_strength=math.hypot(s,c)/total
        bearing=(math.degrees(math.atan2(s,c))/2)%180 if axial_strength>1e-9 else None
        rows.append({"osm_id":oid,"operator_candidates":owners.get(oid,[]),
                     "axial_bearing_grid_deg":bearing,"axial_strength":axial_strength,
                     "surface_max_elevation_m":r.get("max_sampled_m"),
                     "surface_min_elevation_m":r.get("min_sampled_m"),
                     "scenarios":[sensitivity(samples,g,d) for g in gusts for d in directions],
                     "certified_limit_kmh":None,"closure_probability":None,
                     "actual_open_state":None,"terrain_wind_factor":None})
    return {"schema":"alp-wind-sensitivity/1","scope":"uniform_hypothetical_gusts",
            "north_reference":"UTM31N grid north, not true north",
            "gusts_kmh":gusts,"directions_grid_deg":directions,
            "crosswalk_counts":dict(Counter(r["status"] for r in crosswalk["results"])),
            "profiles":rows,"operational_graph_ready":False,
            "warning":"No measured wind, certified limit, cable-height wind or closure forecast."}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("terrain","crosswalk","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args(argv)
    sources={k:getattr(a,k).read_bytes() for k in ("terrain","crosswalk")}
    out=build(json.loads(sources["terrain"]),json.loads(sources["crosswalk"]),
              [40,60,80,100],[i*22.5 for i in range(16)])
    out["source_sha256"]={k:hashlib.sha256(v).hexdigest() for k,v in sources.items()}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"aerialway_profiles":len(out["profiles"]),
                      "scenario_cases":sum(len(r["scenarios"]) for r in out["profiles"]),
                      "crosswalk_counts":out["crosswalk_counts"]}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
