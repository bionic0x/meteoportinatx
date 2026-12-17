#!/usr/bin/env python3
"""ALP-02b: archive aerialways and propose exact name/type crosswalks, never operational edges."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from osm_snow_cannons import fetch

# Search extent is an acquisition envelope, not resort ownership.
BBOX = "42.30,1.88,42.36,1.97"
QUERY = ('[out:json][timeout:90];(way["aerialway"](' + BBOX +
         ');node["aerialway"="station"](' + BBOX + '););out body geom;')
TYPES = {"TCB": {"gondola"}, "TSD": {"chair_lift"}, "TSC": {"chair_lift"},
         "TQ": {"drag_lift", "t-bar", "j-bar", "platter"},
         "CT": {"magic_carpet"}, "TCD": {"rope_tow"}}
PREFIX = re.compile(r"^(tsd|tsc|tcb|tcd|tq|ct|ts)\s+")
# Explicit ID-scoped aliases observed in the frozen 2026-12-17 OSM capture.
# Candidate identities, not confirmed operator crosswalks. No fuzzy matching.
ALIASES = {"masella:cinta": {"la cinta"}, "masella:tgv": {"tgv masella"},
           "masella:freestyle": {"freestyle"}, "la-molina:alabau": {"alabaus"},
           "la-molina:cadi": {"cadi moixero", "telecabina cadi moixero"}}


def normalize(name):
    value = unicodedata.normalize("NFKD", name.casefold())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return PREFIX.sub("", re.sub(r"[^a-z0-9]+", " ", value).strip())


def crosswalk(inventory, raw):
    if not isinstance(raw.get("elements"), list) or raw.get("remark"):
        raise ValueError("incomplete or invalid Overpass response")
    ways, stations, seen = [], [], set()
    for el in raw["elements"]:
        key = (el.get("type"), el.get("id"))
        if key in seen:
            raise ValueError(f"duplicate OSM element: {key}")
        seen.add(key)
        tags = el.get("tags", {})
        if el.get("type") == "node" and tags.get("aerialway") == "station":
            stations.append(el)
        elif el.get("type") == "way" and tags.get("aerialway"):
            if not el.get("geometry") or len(el.get("nodes", [])) != len(el["geometry"]):
                raise ValueError(f"missing aligned geometry/nodes: {key}")
            ways.append(el)
    results, matched = [], set()
    ids = set()
    for lift in inventory["lifts"]:
        if lift["id"] in ids:
            raise ValueError("duplicate inventory id")
        ids.add(lift["id"])
        target = normalize(lift["name"])
        targets = {target} | ALIASES.get(lift["id"], set())
        targets.discard("")
        allowed = TYPES[lift["type"]]
        candidates = [w for w in ways if
                      normalize(w["tags"].get("name", "")) in targets and
                      w["tags"]["aerialway"] in allowed]
        matches = [f"way/{w['id']}" for w in candidates]
        matched.update(matches)
        results.append({"lift_id": lift["id"], "candidate_ids": sorted(matches),
                        "status": "unique_candidate" if len(matches) == 1 else
                        "ambiguous" if matches else "unmatched",
                        "match_method": "exact_or_explicit_id_alias",
                        "reviewed": False, "direction": None, "operational_state": None})
    # One OSM candidate associated with multiple operator records remains ambiguous.
    owners = {}
    for result in results:
        for oid in result["candidate_ids"]:
            owners.setdefault(oid, []).append(result)
    for group in owners.values():
        if len(group) > 1:
            for result in group:
                result["status"] = "ambiguous"
    return {"schema": "alp-lift-crosswalk/1", "evidence_class": "C",
            "attribution": "© OpenStreetMap contributors", "license": "ODbL",
            "operational_graph_ready": False, "official_lift_count": len(results),
            "osm_way_count": len(ways), "osm_station_count": len(stations),
            "results": results, "unmatched_osm_ids": sorted(
                f"way/{w['id']}" for w in ways if f"way/{w['id']}" not in matched),
            "note": "Unique candidate is not verified ownership, direction or connectivity. Cadí aggregate requires section review."}


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path,
                        default=root / "docs/datos/alp/lifts-20261217.json")
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capture", action="store_true", help="explicit network request")
    args = parser.parse_args(argv)
    if args.raw.resolve() == args.out.resolve():
        parser.error("raw and output must differ")
    if args.capture:
        if args.raw.exists():
            parser.error("refusing to overwrite archived capture")
        data = fetch(QUERY)
        if data.get("remark") or not isinstance(data.get("elements"), list):
            raise ValueError("invalid or partial capture")
        args.raw.parent.mkdir(parents=True, exist_ok=True)
        with args.raw.open("x", encoding="utf-8") as handle:
            json.dump({"captured_at": datetime.now(timezone.utc).isoformat(),
                       "query": QUERY, "response": data}, handle, ensure_ascii=False)
    raw = args.raw.read_bytes()
    envelope = json.loads(raw)
    inv = args.inventory.read_bytes()
    output = crosswalk(json.loads(inv), envelope["response"])
    output["source"] = {"capture_sha256": hashlib.sha256(raw).hexdigest(),
                        "inventory_sha256": hashlib.sha256(inv).hexdigest(),
                        "captured_at": envelope["captured_at"], "query": envelope["query"]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print(json.dumps({k: output[k] for k in ("official_lift_count", "osm_way_count",
                                             "osm_station_count")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
