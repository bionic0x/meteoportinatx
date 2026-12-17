#!/usr/bin/env python3
"""Local GLO-30 derivatives for Ax, with verified source and complete horizon coverage.

Uses the V3 UTM grid origin and the existing Horn/TPI and GEO-05 algorithms.
Requires SEPI_DATA outside the repository and the geospatial dependencies.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

from fetch_dem_pirineo import sha256

ROOT = Path(__file__).resolve().parents[1]
TILE = "Copernicus_DSM_COG_10_N42_00_E001_00_DEM.tif"
PAD_M = 6000
FIELDS = ("z", "pendiente", "orientacion", "tpi_1000m")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(entrada, tile, derived, output):
    import numpy as np
    import rasterio
    from rasterio.warp import Resampling, reproject, transform
    from rasterio.windows import Window, from_bounds, transform as window_transform
    import build_terrain_derivatives as td
    import geo05_relieve as relief

    manifest = json.loads((ROOT / "lab/terrain/data/manifest.json").read_text(encoding="utf-8"))
    expected = next(x["sha256"] for x in manifest["teselas_fuente"] if x["archivo"] == TILE)
    actual = sha256(tile)
    require(tile.name == TILE and actual == expected, "GLO-30 tile differs from frozen source")
    with entrada.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows) == 141 and len({r["osm_id"] for r in rows}) == 141
            and all(r["estacion"] == "ax-3-domaines" for r in rows), "Invalid Ax inventory")
    require(not derived.exists() and not output.exists(), "Use new output directories")
    grid, nx, ny, _ = td.utm_grid(30.0)
    xs, ys = transform("EPSG:4326", td.UTM,
                       [float(r["lon"]) for r in rows], [float(r["lat"]) for r in rows])
    w = from_bounds(min(xs)-PAD_M, min(ys)-PAD_M, max(xs)+PAD_M, max(ys)+PAD_M, grid)
    left, top = math.floor(w.col_off), math.floor(w.row_off)
    right, bottom = math.ceil(w.col_off+w.width), math.ceil(w.row_off+w.height)
    require(0 <= left < right <= nx and 0 <= top < bottom <= ny, "Outside V3 grid")
    window = Window(left, top, right-left, bottom-top)
    tr = window_transform(window, grid)
    z = np.full((bottom-top, right-left), np.nan, dtype="float64")
    with rasterio.open(tile) as src:
        require(src.crs.to_epsg() == 4326, "Unexpected source CRS")
        reproject(rasterio.band(src, 1), z, src_transform=src.transform, src_crs=src.crs,
                  src_nodata=src.nodata, dst_transform=tr, dst_crs=td.UTM,
                  dst_nodata=np.nan, resampling=Resampling.bilinear)
    require(bool(np.isfinite(z).all()) and float(z.min()) > -100,
            "Incomplete/nodata DEM; no partial horizon calculation allowed")
    slope, aspect = td.horn(z, 30.0)
    tpi = z - td.box_mean(z, round(1000/30), round(1000/30))
    derived.mkdir(parents=True)
    for field, arr in zip(FIELDS, (z, slope, aspect, tpi)):
        td.write_tif(derived / f"V3_{field}.tif", arr, tr)
    relief.main(["--dem-dir", str(derived), "--entrada", str(entrada),
                 "--salida-dir", str(output)])
    result = output / f"{entrada.stem}-relieve.csv"
    with result.open(encoding="utf-8", newline="") as stream:
        enriched = list(csv.DictReader(stream))
    require(sorted(r["osm_id"] for r in enriched) == sorted(r["osm_id"] for r in rows),
            "Relief inventory IDs changed")
    columns = ["dem_" + k for k in FIELDS] + ["sx_" + k for k in relief.DIRECCIONES] + [
        "rad_pot_30nov_MJm2", "rad_pot_21dic_MJm2"]
    stats = {}
    for key in columns:
        values = [float(r[key]) for r in enriched if r[key] != "UNKNOWN"]
        require(all(math.isfinite(v) for v in values), f"Invalid value in {key}")
        stats[key] = {"valid": len(values), "unknown": len(rows)-len(values),
                      "min": min(values) if values else None,
                      "median": statistics.median(values) if values else None,
                      "max": max(values) if values else None}
    require(all(stats[k]["valid"] == 141 for k in ("dem_z", "dem_pendiente", "dem_tpi_1000m")
                + tuple("sx_" + k for k in relief.DIRECCIONES)), "Incomplete core relief fields")
    report = {"status": "PASS", "source_tile": TILE, "sha256": actual,
              "inventory_sha256": sha256(entrada), "crs": td.UTM,
              "vertical_reference": "EGM2008", "resolution_m": 30,
              "buffer_m": PAD_M, "grid_shape": list(z.shape),
              "assets": len(enriched), "statistics": stats,
              "source": manifest["fuente"], "license": manifest["licencia"],
              "limitations": ["DSM includes canopy/buildings", "Sx is geometry, not wind speed",
                              "Radiation is clear-sky direct only, not observed energy",
                              "No sector assignment or operational snowmaking estimate"]}
    (output / "relief-verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("entrada", "tile", "derived-dir", "out-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.entrada, args.tile, args.derived_dir, args.out_dir)


if __name__ == "__main__":
    main()
