#!/usr/bin/env python3
"""ALP-02: candidate topology from archived GEO-05 OSM geometry, not a routing graph."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path


def coordinate(value):
    if (not isinstance(value, list) or len(value) != 2 or
            any(type(x) not in (int, float) or not math.isfinite(x) for x in value)):
        raise ValueError("invalid WGS84 coordinate")
    lon, lat = value
    if not -180 <= lon <= 180 or not -90 <= lat <= 90:
        raise ValueError("coordinate outside WGS84")
    return lon, lat


def candidates(collections):
    """Exact shared vertices only. No spatial snapping, directions or open states."""
    stats, ways = {}, {}
    vertices = defaultdict(dict)
    for domain, collection in sorted(collections.items()):
        s = dict(total=0, closed=0, unnamed=0, eligible=0, unsupported=0)
        stats[domain] = s
        local_ids = set()
        for f in collection["features"]:
            p = f["properties"]
            if p.get("capa") != "pista":
                continue
            s["total"] += 1
            oid = p["osm_id"]
            if oid in local_ids:
                raise ValueError(f"duplicate object in {domain}: {oid}")
            local_ids.add(oid)
            name = p.get("nombre") or ""
            geom = f["geometry"]
            if not name.strip():
                s["unnamed"] += 1
            if geom.get("type") != "LineString":
                s["unsupported"] += 1
                continue
            coords = [coordinate(x) for x in geom["coordinates"]]
            if len(coords) < 2:
                raise ValueError(f"too few coordinates: {oid}")
            closed = coords[0] == coords[-1]
            if closed:
                s["closed"] += 1
            if closed or not name.strip():
                continue
            s["eligible"] += 1
            record = ways.setdefault(oid, {"osm_id": oid, "name": name,
                                         "domains": [], "coordinates": coords,
                                         "direction": None, "operational_state": None})
            if record["coordinates"] != coords or record["name"] != name:
                raise ValueError(f"conflicting duplicate object: {oid}")
            record["domains"].append(domain)
            for i, point in enumerate(coords):
                roles = vertices[point].setdefault(oid, set())
                roles.add("endpoint" if i in (0, len(coords) - 1) else "interior")
    junctions = []
    for point, refs in sorted(vertices.items()):
        if len(refs) < 2:
            continue
        domains = sorted({d for oid in refs for d in ways[oid]["domains"]})
        junctions.append({"coordinate": list(point), "domains": domains,
                          "members": [{"osm_id": oid, "roles": sorted(roles)}
                                      for oid, roles in sorted(refs.items())],
                          "review": "pending", "traversable": None})
    return {"schema": "alp-topology-candidates/1", "evidence_class": "C",
            "license": "ODbL", "attribution": "© OpenStreetMap contributors",
            "operational_graph_ready": False, "direction_method": None,
            "lift_inventory": None, "access_inventory": None,
            "stats": stats, "unique_eligible_ways": len(ways),
            "shared_vertices": len(junctions),
            "cross_domain_shared_vertices": sum(len(j["domains"]) > 1 for j in junctions),
            "ways": [ways[k] for k in sorted(ways)], "junctions": junctions,
            "limitations": ["Geometry only; coincident coordinates are not proof of traversability.",
                            "Closed rings and unnamed ways excluded pending review.",
                            "No lifts, access points, DEM directions or opening observations.",
                            "Zero cross-domain vertices does not mean the resorts are disconnected."]}


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm-dir", type=Path, default=root / "docs/datos/innivacion/osm")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    collections, sources = {}, {}
    for domain in ("masella", "la-molina"):
        path = args.osm_dir / f"{domain}.geojson"
        raw = path.read_bytes()
        collections[domain] = json.loads(raw)
        sources[domain] = {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest(),
                           "metadata": collections[domain].get("metadata")}
    result = candidates(collections)
    result["sources"] = sources
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("stats", "unique_eligible_ways",
                                            "shared_vertices", "cross_domain_shared_vertices")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
