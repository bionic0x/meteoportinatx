#!/usr/bin/env python3
"""Grandvalira GLO-30 replay using the existing AX graph and profile kernels."""
import argparse
import hashlib
import json
from pathlib import Path

from geo05_ax_grafo import build as build_graph
from geo05_ax_perfiles import build as build_profiles

SOURCE_BLOB = "36b6df6bde2cdbf3bf6f1865224ef3622a4e7e62"
TILE_SHA256 = "dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad"


def replay(features, elevation):
    graph = build_graph(features, elevation)
    profiles = build_profiles(graph)
    return graph, profiles


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("geojson", "dem", "out-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    import rasterio
    from rasterio.warp import transform

    raw = args.geojson.read_bytes()
    if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != SOURCE_BLOB:
        raise ValueError("Frozen OSM source changed")
    if digest(args.dem) != TILE_SHA256:
        raise ValueError("Unverified GLO-30 source tile")
    features = json.loads(raw)["features"]
    coords = sorted({tuple(p) for f in features if f["properties"].get("capa") == "pista"
                     for p in f["geometry"]["coordinates"]})
    elevations = {}
    with rasterio.open(args.dem) as ds:
        if ds.crs is None:
            raise ValueError("Missing DEM CRS")
        xs, ys = transform("EPSG:4326", ds.crs, [p[0] for p in coords], [p[1] for p in coords])
        for p, x, y, sample in zip(coords, xs, ys, ds.sample(zip(xs, ys), masked=True)):
            v = sample[0]
            inside = ds.bounds.left <= x < ds.bounds.right and ds.bounds.bottom < y <= ds.bounds.top
            elevations[p] = float(v) if inside and not getattr(v, "mask", False) else None

    graph, profiles = replay(features, elevations.get)
    if graph["summary"]["ways"] != 514 or graph["summary"]["vertices"] != 11120:
        raise ValueError("Unexpected frozen inventory")
    graph.update(source_sha256=hashlib.sha256(raw).hexdigest(), dem_sha256=TILE_SHA256,
                 dem_sampling="native GLO-30 DSM nearest cell; EGM2008")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    graph_raw = json.dumps(graph, ensure_ascii=False, allow_nan=False).encode()
    (args.out_dir / "graph.json").write_bytes(graph_raw)
    profiles["source_sha256"] = hashlib.sha256(graph_raw).hexdigest()
    profiles["dem_sha256"] = TILE_SHA256
    (args.out_dir / "profiles.json").write_text(json.dumps(profiles, ensure_ascii=False,
                                                           allow_nan=False), encoding="utf-8")
    print(json.dumps({"graph": graph["summary"], "profiles": profiles["summary"]}))


if __name__ == "__main__":
    main()
