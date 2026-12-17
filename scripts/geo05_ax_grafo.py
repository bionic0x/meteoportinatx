#!/usr/bin/env python3
"""AX-E6a: exact-coordinate OSM downhill topology, not an operational routing graph."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from collections import defaultdict, Counter
from pathlib import Path
import osm_estaciones as osm

def build(features, elevation=None):
    nodes, edges, adj = {}, [], defaultdict(set)
    ways = set()
    for f in features:
        p = f["properties"]
        if p.get("capa") != "pista":
            continue
        oid = p["osm_id"]
        if oid in ways:
            raise ValueError("Duplicate way")
        ways.add(oid)
        coords = [tuple(x) for x in f["geometry"]["coordinates"]]
        for a,b in zip(coords, coords[1:]):
            if a == b:
                continue
            for point in (a,b):
                if point not in nodes:
                    z = elevation(point) if elevation else None
                    nodes[point] = {"id": len(nodes), "lon": point[0], "lat": point[1],
                                    "z_m": z if z is not None and math.isfinite(z) else None}
            u,v = nodes[a]["id"],nodes[b]["id"]
            za,zb = nodes[a]["z_m"],nodes[b]["z_m"]
            # Direction is only a DEM endpoint diagnostic, never a routing permission.
            dz = za-zb if za is not None and zb is not None else None
            direction = ("UNKNOWN" if dz is None or abs(dz)<10 else
                         "u_to_v" if dz>0 else "v_to_u")
            edges.append({"u":u,"v":v,"way":oid,"name":p.get("nombre") or None,
                          "difficulty":p.get("dificultad") or None,
                          "length_m":osm.longitud([a,b]),"dz_m":dz,
                          "dem_direction_hint":direction,"operational_status":None})
            adj[u].add(v)
            adj[v].add(u)
    visited=set()
    components=[]
    for n in nodes.values():
        u=n["id"]
        if u in visited:
            continue
        stack=[u]; visited.add(u); group=[]
        while stack:
            v=stack.pop(); group.append(v)
            for w in adj[v]:
                if w not in visited:
                    visited.add(w); stack.append(w)
        components.append(sorted(group))
    components.sort(key=lambda c:(-len(c),c[0]))
    # Component elevation envelope, not a directional or operational route.
    by_id = {n["id"]: n for n in nodes.values()}
    envelopes = []
    for component in components:
        valid = [by_id[n]["z_m"] for n in component if by_id[n]["z_m"] is not None]
        complete = len(valid) == len(component)
        envelopes.append({"vertices": len(component), "valid_elevations": len(valid),
                          "min_z_m": min(valid) if valid else None,
                          "max_z_m": max(valid) if valid else None,
                          "connected_elevation_range_m": max(valid)-min(valid) if complete and valid else None,
                          "skiable_vertical_m": None})
    lengths=defaultdict(float)
    for e in edges:
        lengths[e["difficulty"] or "UNKNOWN"]+=e["length_m"]
    zvals=[n["z_m"] for n in nodes.values() if n["z_m"] is not None]
    return {"nodes":list(nodes.values()),"edges":edges,"components":components,
            "summary":{"ways":len(ways),"vertices":len(nodes),"edges":len(edges),
                       "components":len(components),"component_sizes":[len(c) for c in components],
                       "component_elevation_envelopes":envelopes,
                       "length_m":sum(e["length_m"] for e in edges),
                       "length_by_difficulty_m":dict(lengths),"dem_valid_vertices":len(zvals),
                       "min_z_m":min(zvals) if zvals else None,"max_z_m":max(zvals) if zvals else None,
                       "direction_hints":dict(Counter(e["dem_direction_hint"] for e in edges)),
                       "lifts":None,"open_ways":None},
            "limitations":["Exact coordinate equality, not original OSM node identity",
                           "No snapping, crossing intersection inference or lift edges",
                           "DEM direction hints use a 10m design threshold; not ski routing",
                           "DSM elevations approximate; network elevation range is not connected descent",
                           "Way lengths may overlap; not commercial piste kilometres",
                           "OSM class C, ODbL, © OpenStreetMap contributors"]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--geojson",type=Path,required=True)
    p.add_argument("--dem",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    import rasterio
    from rasterio.warp import transform
    raw=a.geojson.read_bytes()
    with rasterio.open(a.dem) as ds:
        def elevation(point):
            x,y=transform("EPSG:4326",ds.crs,[point[0]],[point[1]])
            if not (ds.bounds.left<=x[0]<ds.bounds.right and ds.bounds.bottom<y[0]<=ds.bounds.top):
                return None
            v=next(ds.sample([(x[0],y[0])],masked=True))[0]
            return None if getattr(v,"mask",False) else float(v)
        r=build(json.loads(raw)["features"],elevation)
    if r["summary"]["ways"]!=109:
        raise ValueError("Unexpected frozen downhill inventory")
    r["source_sha256"]=hashlib.sha256(raw).hexdigest()
    r["dem_sha256"]=hashlib.sha256(a.dem.read_bytes()).hexdigest()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(r,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps(r["summary"]))

if __name__=="__main__":
    main()
