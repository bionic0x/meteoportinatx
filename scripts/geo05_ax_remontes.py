#!/usr/bin/env python3
"""AX-E6b: independently captured OSM lift/downhill node topology; not routing."""
from __future__ import annotations
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import osm_estaciones as osm
import osm_snow_cannons as source

BBOX = (42.64, 1.77, 42.72, 1.84)
LIFT_TYPES = {"cable_car", "gondola", "chair_lift", "mixed_lift", "drag_lift",
              "t-bar", "j-bar", "platter", "rope_tow", "magic_carpet"}

def query():
    b = ",".join(map(str, BBOX))
    return ('[out:json][timeout:90];('
            f'way["piste:type"="downhill"]({b});way["aerialway"]({b});'
            'way(860985207););out body geom;')

def build(payload):
    elements = payload.get("elements", [])
    boundaries = [e for e in elements if e.get("type") == "way" and e.get("id") == 860985207]
    if len(boundaries) != 1:
        raise ValueError("Missing or duplicate Ax boundary")
    ring = osm._geom(boundaries[0])
    if len(ring) < 4 or ring[0] != ring[-1] or "ax" not in osm._nombre(boundaries[0].get("tags", {})):
        raise ValueError("Unexpected Ax boundary")
    ways, nodes, excluded, seen = [], {}, [], set()
    for e in elements:
        if e.get("type") != "way" or e.get("id") == 860985207:
            continue
        tags = e.get("tags", {})
        lift = tags.get("aerialway")
        kind = "lift" if lift in LIFT_TYPES else "piste" if tags.get("piste:type") == "downhill" else None
        if kind is None:
            continue
        ident = e["id"]
        if ident in seen:
            raise ValueError("Duplicate way")
        seen.add(ident)
        g = osm._geom(e)
        ids = e.get("nodes", [])
        if len(g) < 2 or len(g) != len(ids):
            excluded.append({"way": ident, "reason": "missing_node_geometry"})
            continue
        if not osm.punto_en_anillo(g[len(g)//2], ring):
            excluded.append({"way": ident, "reason": "midpoint_outside"})
            continue
        if any(k in tags for k in ("disused:aerialway", "abandoned:aerialway", "construction:aerialway")) or tags.get("disused") == "yes" or tags.get("abandoned") == "yes":
            excluded.append({"way": ident, "reason": "lifecycle_tag"})
            continue
        for n, point in zip(ids, g):
            if n in nodes and nodes[n] != point:
                raise ValueError("Conflicting coordinates for OSM node")
            nodes[n] = point
        ways.append({"id": ident, "kind": kind, "type": lift if kind == "lift" else "downhill",
                     "name": tags.get("piste:name") or tags.get("name"),
                     "nodes": ids, "length_m": osm.longitud(g),
                     "operational_status": None})
    pistes = [w for w in ways if w["kind"] == "piste"]
    lifts = [w for w in ways if w["kind"] == "lift"]
    piste_nodes = {n for w in pistes for n in w["nodes"]}
    connections = []
    for w in lifts:
        for i in (0, -1):
            n = w["nodes"][i]
            connections.append({"lift_way": w["id"], "endpoint": "first" if i == 0 else "last",
                                "node": n, "shared_piste_node": n in piste_nodes})
    return {"ways": ways, "nodes": [{"id": n, "lon": p[0], "lat": p[1]} for n,p in nodes.items()],
            "endpoint_connections": connections, "excluded": excluded,
            "summary": {"piste_ways": len(pistes), "lift_ways": len(lifts),
                        "lift_types": dict(Counter(w["type"] for w in lifts)),
                        "shared_lift_endpoint_records": sum(c["shared_piste_node"] for c in connections),
                        "endpoint_records": len(connections), "excluded_ways": len(excluded)},
            "limitations": ["New capture separate from frozen November inventory",
                            "Midpoint boundary classification; may exclude valley access",
                            "Lift ways are not unique official installations",
                            "Shared node identity is not operational transfer permission",
                            "No snapping, direction, capacity, opening or route inference",
                            "ODbL; © OpenStreetMap contributors"]}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--from-json", type=Path)
    a = p.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    raw = a.from_json.read_bytes() if a.from_json else json.dumps(source.fetch(query()), ensure_ascii=False).encode()
    (a.out_dir / "capture.json").write_bytes(raw)
    report = build(json.loads(raw))
    report["source_sha256"] = hashlib.sha256(raw).hexdigest()
    report["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
    report["query"] = query()
    (a.out_dir / "lift-topology.json").write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(json.dumps(report["summary"]))
    if not report["summary"]["lift_ways"] or not report["summary"]["piste_ways"]:
        raise ValueError("No complete lift/piste evidence")

if __name__ == "__main__":
    main()
