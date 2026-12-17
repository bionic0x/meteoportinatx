#!/usr/bin/env python3
"""AX-E7a: build a self-contained bilingual experimental piste explorer."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def build(graph, profiles, overlay, geo=None, lifts=None):
    if overlay.get("kind") not in ("SHADOW", "SYNTHETIC"):
        raise ValueError("Unlabelled overlay")
    nodes = {n["id"]: n for n in graph["nodes"]}
    rows = {r["osm_id"]: r for r in overlay["pistes"]}
    if len(rows) != len(overlay["pistes"]) or set(rows) != set(profiles["profiles"]):
        raise ValueError("Piste inventory mismatch")
    if len(nodes) != len(graph["nodes"]):
        raise ValueError("Duplicate graph vertices")
    times = overlay["times"]
    if not times:
        raise ValueError("Missing time axis")
    result = []
    for ident, r in sorted(rows.items()):
        p = profiles["profiles"][ident]
        points = []
        for point in p["points"]:
            n = nodes[point["node"]]
            points.append([n["lon"], n["lat"], point["distance_m"], point["z_m"]])
        weather = {}
        for m, series in r["weather_by_model"].items():
            if len(series) != len(times):
                raise ValueError("Weather axis mismatch")
            weather[m] = [[x["tw_median_c"], x["valid_assets"]] for x in series]
        result.append({"id": ident, "name": r["name"], "difficulty": r["difficulty"],
                       "points": points, "length_m": p["length_m"],
                       "endpoint_drop_m": p["endpoint_drop_m"],
                       "controlled_assets": len(r["controlled_assets"]),
                       "ambiguous_candidates": len(r["ambiguous_candidates"]),
                       "retention_pct": r["retention_central_72h_pct"],
                       "retention_valid_assets": r["retention_valid_assets"],
                       "weather": weather, "official_open": None})
    cannons = []
    if geo is not None:
        for f in geo["features"]:
            p = f["properties"]
            if p.get("capa") == "canon":
                cannons.append({"id": p["osm_id"], "point": f["geometry"]["coordinates"],
                                "state": p["pista_estado"], "candidates": p.get("pista_candidatas", [])})
        if len(cannons) != len({c["id"] for c in cannons}):
            raise ValueError("Duplicate cannon IDs")
    lift_ways = []
    if lifts is not None:
        coords = {n["id"]: [n["lon"], n["lat"]] for n in lifts["nodes"]}
        for w in lifts["ways"]:
            if w["kind"] == "lift":
                lift_ways.append({"id": w["id"], "name": w["name"], "type": w["type"],
                                  "points": [coords[n] for n in w["nodes"]]})
    return {"cannons": cannons, "lift_ways": lift_ways,
            "cannon_inventory_status": "FROZEN_20261130" if geo is not None else "UNKNOWN",
            "lift_inventory_status": "SEPARATE_CAPTURE" if lifts is not None else "UNKNOWN",
            "lift_retrieved_utc": lifts.get("retrieved_utc") if lifts is not None else None,
            "schema": "ax-explorer/1", "kind": overlay["kind"],
            "issued_utc": overlay.get("issued_utc"), "times": times,
            "pistes": result, "operational_skiable_vertical_m": None,
            "license": "ODbL", "attribution": "© OpenStreetMap contributors"}


def render(data, template):
    # Prevent an untrusted OSM name from terminating the JSON script element.
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    if template.count("__AX_DATA__") != 1:
        raise ValueError("Invalid explorer template")
    return template.replace("__AX_DATA__", payload)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("graph", "profiles", "overlay", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--geojson", type=Path, required=True)
    p.add_argument("--lift-dir", type=Path)
    a = p.parse_args()
    raw = {k: getattr(a,k).read_bytes() for k in ("graph","profiles","overlay")}
    d = {k: json.loads(v) for k,v in raw.items()}
    if d["profiles"].get("source_sha256") != digest(raw["graph"]):
        raise ValueError("Profile graph hash mismatch")
    if d["overlay"]["source_sha256"]["graph"] != digest(raw["graph"]):
        raise ValueError("Overlay graph hash mismatch")
    raw["geojson"] = a.geojson.read_bytes()
    if d["graph"].get("source_sha256") != digest(raw["geojson"]) or d["overlay"]["source_sha256"]["geojson"] != digest(raw["geojson"]):
        raise ValueError("Geography hash mismatch")
    lifts = None
    if a.lift_dir and (a.lift_dir / "lift-topology.json").is_file() and (a.lift_dir / "capture.json").is_file():
        raw["lifts"] = (a.lift_dir / "lift-topology.json").read_bytes()
        raw["lift_capture"] = (a.lift_dir / "capture.json").read_bytes()
        lifts = json.loads(raw["lifts"])
        if lifts.get("source_sha256") != digest(raw["lift_capture"]):
            raise ValueError("Lift capture hash mismatch")
    data = build(d["graph"],d["profiles"],d["overlay"],json.loads(raw["geojson"]),lifts)
    if len(data["cannons"]) != 141:
        raise ValueError("Unexpected frozen cannon inventory")
    if len(data["pistes"]) != 109:
        raise ValueError("Unexpected frozen inventory")
    data["source_sha256"] = {k:digest(v) for k,v in raw.items()}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(render(data,(ROOT/"src/ax_explorer.html").read_text(encoding="utf-8")),encoding="utf-8")
    print(json.dumps({"kind":data["kind"],"pistes":len(data["pistes"]),"hours":len(data["times"]),
                      "bytes":a.out.stat().st_size}))


if __name__=="__main__":
    main()
