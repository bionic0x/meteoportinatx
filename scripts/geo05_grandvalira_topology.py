#!/usr/bin/env python3
"""Undirected coordinate-only topology audit; NOT a routing or lift graph."""
import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/datos/innivacion/osm/grandvalira.geojson"


def distance(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2-lat1)/2)**2 +
         math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2)
    return 6371000 * 2 * math.asin(min(1.0, math.sqrt(h)))


def point(value):
    if (len(value) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float))
                              or not math.isfinite(v) for v in value)):
        raise ValueError("Invalid coordinate")
    lon, lat = value
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Coordinate out of range")
    return lon, lat


def audit(collection):
    parent = {}
    owners = defaultdict(set)
    edges = Counter()
    seen = set()
    raw_m = 0.0
    zero = 0

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for f in collection["features"]:
        props = f["properties"]
        if props.get("capa") != "pista":
            continue
        ident = props["osm_id"]
        if ident in seen:
            raise ValueError("Duplicate piste ID")
        seen.add(ident)
        geom = f["geometry"]
        if geom["type"] != "LineString" or len(geom["coordinates"]) < 2:
            raise ValueError("Invalid piste geometry")
        seq = [point(v) for v in geom["coordinates"]]
        for a in seq:
            parent.setdefault(a, a)
            owners[a].add(ident)
        for a, b in zip(seq, seq[1:]):
            if a == b:
                zero += 1
                continue
            edges[tuple(sorted((a, b)))] += 1
            raw_m += distance(a, b)
            parent[root(a)] = root(b)
    sizes = Counter(root(v) for v in parent)
    return {
        "features": len(seen), "vertices": len(parent),
        "raw_edges": sum(edges.values()), "zero_segments": zero,
        "unique_edges": len(edges),
        "repeated_edges": sum(n > 1 for n in edges.values()),
        "redundant_occurrences": sum(edges.values()) - len(edges),
        "shared_vertices": sum(len(ids) > 1 for ids in owners.values()),
        "components": len(sizes),
        "component_sizes": sorted(sizes.values(), reverse=True),
        "raw_length_m": round(raw_m),
        "unique_edge_length_m": round(sum(distance(a, b) for a, b in edges)),
        "direction": None, "lift_connections": None,
        "sector_assignment": None, "operational_routing": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    result = audit(json.loads(raw))
    result["source_sha256"] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
