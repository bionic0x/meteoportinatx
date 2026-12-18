#!/usr/bin/env python3
"""Offline audit of the archived OSM snapshot. No routing or production inference."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OSM = ROOT / "docs/datos/innivacion/osm"
NAMES = ("grandvalira-pistas.csv", "grandvalira-canones-relieve.csv", "grandvalira.geojson")


def blob_id(path):
    raw = path.read_bytes()
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def counts(rows, field):
    return dict(Counter(r.get(field) or "UNKNOWN" for r in rows))


def audit(folder):
    pistes = read_csv(folder / NAMES[0])
    guns = read_csv(folder / NAMES[1])
    features = json.loads((folder / NAMES[2]).read_text(encoding="utf-8"))["features"]
    z = []
    bins = Counter()
    for gun in guns:
        try:
            value = float(gun["dem_z"])
            if not math.isfinite(value):
                raise ValueError("nonfinite DEM")
        except (ValueError, TypeError):
            bins["UNKNOWN"] += 1
            continue
        z.append(value)
        low = math.floor(value / 200) * 200
        bins[f"{low}-{low + 200}"] += 1
    return {
        "source_blobs": {name: blob_id(folder / name) for name in NAMES},
        "pistes": {
            "segments": len(pistes),
            "unique_ids": len({r["osm_id"] for r in pistes}),
            "named": sum(bool(r["nombre"]) for r in pistes),
            "unnamed": sum(not r["nombre"] for r in pistes),
            "unique_names": len({r["nombre"] for r in pistes if r["nombre"]}),
            "raw_segment_length_m": sum(int(r["longitud_m"]) for r in pistes),
            "difficulty": counts(pistes, "dificultad"),
            "snowmaking_tags": counts(pistes, "innivacion_osm"),
        },
        "guns": {
            "candidates": len(guns),
            "unique_ids": len({r["osm_id"] for r in guns}),
            "association": counts(guns, "pista_estado"),
            "types": counts(guns, "tipo"),
            "known_models": sum(bool(r["modelo_osm"]) for r in guns),
            "dem_elevation_m": {
                "count": len(z), "min": min(z) if z else None,
                "median": statistics.median(z) if z else None,
                "max": max(z) if z else None,
            },
            "altitude_bands_m": dict(bins),
        },
        "geometry_layers": counts([f["properties"] for f in features], "capa"),
        "sector_assignment": None,
        "lift_inventory": None,
        "hydraulic_connections": None,
        "operational_use": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=OSM)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder), ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
