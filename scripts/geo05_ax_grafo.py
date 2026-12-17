#!/usr/bin/env python3
"""AX-E6a: OSM network inventory, not a routable or operational ski map."""
import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import osm_estaciones as oe
import geo05_ax_replay as ar
from osm_snow_cannons import fetch

LIFTS = {"cable_car", "gondola", "chair_lift", "mixed_lift", "drag_lift",
         "t-bar", "j-bar", "platter", "rope_tow", "magic_carpet"}
QUERY = ('[out:json][timeout:90];(way["landuse"="winter_sports"](42.63,1.76,42.74,1.85);'
         'way["piste:type"="downhill"](42.63,1.76,42.74,1.85);'
         'way["aerialway"](42.63,1.76,42.74,1.85););out body geom;')


def graph(elements):
    limits, pistes, _ = oe.extraer(elements)
    rings = oe.limites_de(ar.AX, limits)
    if not rings:
        raise ValueError("Missing Ax boundary")
    def inside(p):
        return any(oe.punto_en_anillo(p, a) for lim in rings for a in lim["anillos"])
    ids = {p["osm_id"] for p in pistes if inside(p["geom"][len(p["geom"])//2])}
    ways = []
    for e in elements:
        if e["type"] != "way":
            continue
        tags = e.get("tags", {})
        g = oe._geom(e)
        if len(g) < 2:
            continue
        ident = f"way/{e['id']}"
        if ident in ids:
            kind = "piste"
        elif tags.get("aerialway") in LIFTS and any(inside(p) for p in g):
            kind = "lift"
        else:
            continue
        # A partial/null geometry cannot establish node correspondence.
        nodes = e.get("nodes", [])
        exact = len(nodes) == len(g) == len(e.get("geometry", []))
        ways.append({"id": ident, "kind": kind, "geometry": g,
                     "nodes": nodes if exact else None,
                     "name": tags.get("piste:name") or tags.get("name") or None,
                     "difficulty": tags.get("piste:difficulty"),
                     "aerialway": tags.get("aerialway"),
                     "length_m": round(oe.longitud(g), 1),
                     "operational_status": "UNKNOWN"})
    if not ways:
        raise ValueError("No Ax ways")
    if len({w["id"] for w in ways}) != len(ways):
        raise ValueError("Duplicate way IDs")
    # Two distinct graphs: explicit shared OSM node IDs vs geometric coincidences.
    # Neither provides directed skiability or validated lift transfers.
    def components(mode):
        buckets = defaultdict(set)
        adjacency = {w["id"]: set() for w in ways}
        for w in ways:
            keys = w["nodes"] if mode == "node" else w["geometry"]
            if keys is not None:
                for key in keys:
                    buckets[key].add(w["id"])
        for linked in buckets.values():
            for k in linked:
                adjacency[k].update(linked - {k})
        seen, groups = set(), []
        for k in sorted(adjacency):
            if k in seen:
                continue
            todo, group = [k], []
            seen.add(k)
            while todo:
                cur = todo.pop()
                group.append(cur)
                for nxt in adjacency[cur] - seen:
                    seen.add(nxt)
                    todo.append(nxt)
            groups.append(sorted(group))
        return sorted(groups, key=lambda g: (-len(g), g))
    topo, geometric = components("node"), components("geom")
    return {"ways": ways, "counts": dict(Counter(w["kind"] for w in ways)),
            "piste_way_length_km": sum(w["length_m"] for w in ways if w["kind"]=="piste")/1000,
            "ways_with_node_ids": sum(w["nodes"] is not None for w in ways),
            "shared_node_components": topo, "geometric_candidate_components": geometric,
            "directed_routing": None, "skiable_vertical_m": None,
            "operational_opening": None,
            "limitations": ["Way segments are not unique official pistes",
                            "Midpoint piste classification; lift candidates touch boundary, membership not operator-confirmed",
                            "Shared nodes do not establish traversability; geometry-only connections are candidates",
                            "No proximity snapping or intersection inference; no direction or gradient verification",
                            "Lift absence in historical query is UNKNOWN, not zero lifts"],
            "license": "ODbL", "attribution": "© OpenStreetMap contributors"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.live:
        payload = fetch(QUERY)
        raw = json.dumps(payload, ensure_ascii=False).encode()
        (args.out_dir / "live-source.json").write_bytes(raw)
        mode = "new_capture"
    else:
        raw = gzip.decompress((ar.BASE / "overpass-20261130.json.gz").read_bytes())
        payload = json.loads(raw)
        mode = "frozen_20261130"
    report = graph(payload["elements"])
    if not args.live and report["counts"].get("piste") != 109:
        raise ValueError("Frozen piste inventory changed")
    report.update(mode=mode, source_sha256=hashlib.sha256(raw).hexdigest(),
                  source_osm_timestamp=payload.get("osm3s", {}).get("timestamp_osm_base"),
                  processed_utc=datetime.now(timezone.utc).isoformat(),
                  lift_inventory_status="CANDIDATES_ONLY" if args.live else "NOT_REQUESTED")
    (args.out_dir / (mode+".json")).write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in
                      ("ways", "shared_node_components", "geometric_candidate_components")},
                     ensure_ascii=False))
    print(json.dumps({"shared_node_component_sizes":[len(g) for g in report["shared_node_components"]],
                      "geometric_component_sizes":[len(g) for g in report["geometric_candidate_components"]]}))


if __name__ == "__main__":
    main()
