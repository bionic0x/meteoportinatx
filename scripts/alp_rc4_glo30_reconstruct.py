"""Bounded reconstruction of RC4 station terrain from one SHA-pinned GLO-30 tile."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import urllib.request

from alp_rc4 import STATIONS

TILE = "Copernicus_DSM_COG_10_N42_00_E001_00_DEM"
URL = f"https://copernicus-dem-30m.s3.amazonaws.com/{TILE}/{TILE}.tif"
EXPECTED_SHA256 = "dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad"
MAX_BYTES = 128 * 1024 * 1024
CRS = "EPSG:32631"
PIXEL = 30
HALF = 33  # round(1000 / 30), same square window as GEO-01 V3
SIZE = 2 * HALF + 1
X0, Y0 = 325080, 4790070  # GEO-01 V3 full-grid origin from its manifest


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def acquire(path):
    """One explicit static-data request, no retries or credentials."""
    with urllib.request.urlopen(URL, timeout=90) as r:
        if r.geturl() != URL:
            raise ValueError("unexpected DEM redirect")
        n = 0
        with path.open("xb") as f:
            while True:
                block = r.read(1024 * 1024)
                if not block:
                    break
                n += len(block)
                if n > MAX_BYTES:
                    raise ValueError("DEM download exceeds bound")
                f.write(block)
    if sha(path) != EXPECTED_SHA256:
        raise ValueError("original DEM hash mismatch")


def window_origin(x, y):
    if not all(math.isfinite(v) for v in (x, y)):
        raise ValueError("invalid UTM coordinates")
    col = math.floor((x-X0)/PIXEL)
    row = math.floor((Y0-y)/PIXEL)
    return X0+(col-HALF)*PIXEL, Y0-(row-HALF)*PIXEL, row, col


def measure(values):
    """Same full square support as V3 box mean, but fail closed on any NODATA."""
    if len(values) != SIZE or any(len(row) != SIZE for row in values):
        raise ValueError("incorrect TPI window size")
    flat = [v for row in values for v in row]
    if not all(math.isfinite(v) and -500 < v < 9000 for v in flat):
        return {"state": "UNKNOWN", "dem_z_m": None, "tpi_1000m_m": None}
    z = values[HALF][HALF]
    return {"state": "RECONSTRUCTED_PENDING_REVIEW",
            "dem_z_m": z, "tpi_1000m_m": z - math.fsum(flat)/len(flat)}


def reconstruct(tile, manifest):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling, transform

    raw = manifest.read_bytes()
    doc = json.loads(raw)
    pins = [r["sha256"] for r in doc["entradas"]["glo30"] if r["archivo"] == TILE+".tif"]
    if (pins != [EXPECTED_SHA256] or sha(tile) != EXPECTED_SHA256
            or doc["crs_trabajo"] != CRS or doc["caja_utm"] != [325080,4644450,493560,4790070]
            or doc["rejillas"]["V3"]["dx_m"] != PIXEL
            or 1000 not in doc["parametros"]["tpi_radios_m"]):
        raise ValueError("GEO-01 source or grid identity mismatch")
    rows = {}
    with rasterio.open(tile) as src:
        if src.crs.to_epsg() != 4326 or src.count != 1:
            raise ValueError("unexpected source raster")
        for sid, station in sorted(STATIONS.items()):
            # All study stations and the full 1 km support lie inside this source tile.
            lon, lat = station["lon"], station["lat"]
            if not (1.03 < lon < 1.97 and 42.03 < lat < 42.97):
                raise ValueError("station outside bounded tile interior")
            x, y = transform("EPSG:4326", CRS, [lon], [lat])
            west, north, row, col = window_origin(x[0], y[0])
            dest = np.full((SIZE, SIZE), np.nan, dtype=np.float64)
            reproject(rasterio.band(src, 1), dest, src_transform=src.transform,
                      src_crs=src.crs, src_nodata=src.nodata,
                      dst_transform=from_origin(west, north, PIXEL, PIXEL),
                      dst_crs=CRS, dst_nodata=np.nan, resampling=Resampling.bilinear,
                      num_threads=1)
            result = measure(dest.tolist())
            z = result["dem_z_m"]
            result.update(station=station, grid_index=[row,col],
                          dem_minus_station_m=z-station["elevation_m"] if z is not None else None,
                          approved_for_m2=False)
            rows[sid] = result
    return {"schema": "alp-rc4-glo30-station-reconstruction/1", "operational": False,
            "source_tile": TILE, "source_sha256": EXPECTED_SHA256,
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "crs": CRS, "pixel_m": PIXEL, "window_cells": SIZE,
            "tpi_support": "square 33 cells each side; full finite support required",
            "rasterio_version": rasterio.__version__, "gdal_version": rasterio.__gdal_version__,
            "stations": rows,
            "note": "Hash-identical raw DSM, aligned local reprojection; not a byte-identical proof of historical derived rasters. Review before M2."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tile", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        acquire(args.tile)
    result = reconstruct(args.tile, args.manifest)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
