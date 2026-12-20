"""Station-scale and valley-scale TPI plus GEO-05 Sx, diagnostic only."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import alp_rc4_glo30_reconstruct as dem
from geo05_relieve import sx, DIRECCIONES

RADII = (250, 500, 1000, 3000, 5000)
HALF = round(max(RADII)/dem.PIXEL)
SIZE = 2*HALF+1


def usable(v):
    return math.isfinite(v) and -500 < v < 9000


def tpi(values, radius):
    if radius not in RADII or len(values) != SIZE or any(len(r) != SIZE for r in values):
        raise ValueError("unexpected TPI support")
    half = round(radius/dem.PIXEL)
    support = [v for row in values[HALF-half:HALF+half+1]
               for v in row[HALF-half:HALF+half+1]]
    if not all(usable(v) for v in support):
        return None
    return values[HALF][HALF] - math.fsum(support)/len(support)


def sampler(values, west, north):
    def sample(x, y):
        i = math.floor((north-y)/dem.PIXEL)
        j = math.floor((x-west)/dem.PIXEL)
        if not (0 <= i < SIZE and 0 <= j < SIZE):
            return None
        v = values[i][j]
        return v if usable(v) else None
    return sample


def describe(values, west, north, x, y):
    sample = sampler(values, west, north)
    z = sample(x, y)
    return {"dem_z_m": z, "tpi_m": {str(r): tpi(values, r) for r in RADII},
            "sx_deg": {k: sx(sample, x, y, z, az) if z is not None else None
                       for k, az in DIRECCIONES.items()},
            "approved_for_m2": False, "review_state": "PENDING"}


def evaluate(tile, manifest):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling, transform

    # Reuse original manifest/hash/grid validation and independently compare 1km result.
    baseline = dem.reconstruct(tile, manifest)
    raw = manifest.read_bytes()
    doc = json.loads(raw)
    if not set(RADII) <= set(doc["parametros"]["tpi_radios_m"]):
        raise ValueError("multiscale support not in original manifest")
    rows = {}
    with rasterio.open(tile) as src:
        for sid, station in sorted(dem.STATIONS.items()):
            x, y = transform("EPSG:4326", dem.CRS, [station["lon"]], [station["lat"]])
            _, _, i, j = dem.window_origin(x[0], y[0])
            west = dem.X0+(j-HALF)*dem.PIXEL
            north = dem.Y0-(i-HALF)*dem.PIXEL
            dest = np.full((SIZE, SIZE), np.nan, dtype=np.float64)
            reproject(rasterio.band(src, 1), dest, src_transform=src.transform,
                      src_crs=src.crs, src_nodata=src.nodata,
                      dst_transform=from_origin(west, north, dem.PIXEL, dem.PIXEL),
                      dst_crs=dem.CRS, dst_nodata=np.nan, resampling=Resampling.bilinear,
                      num_threads=1)
            rec = describe(dest.tolist(), west, north, x[0], y[0])
            base = baseline["stations"][sid]
            # Different local warp extent can change interpolation slightly; flag, do not hide.
            a, b = rec["tpi_m"]["1000"], base["tpi_1000m_m"]
            delta = a-b if a is not None and b is not None else None
            rec.update(station=station, grid_index=[i,j], tpi_1km_delta_vs_small_window_m=delta,
                       common_1km_check="PASS" if delta is not None and abs(delta)<=.1 else "REVIEW",
                       dem_minus_station_m=rec["dem_z_m"]-station["elevation_m"]
                       if rec["dem_z_m"] is not None else None)
            rows[sid] = rec
    if dem.sha(tile) != dem.EXPECTED_SHA256 or manifest.read_bytes() != raw:
        raise ValueError("source changed")
    return {"schema": "alp-rc4-station-multiscale/1", "source_sha256": dem.EXPECTED_SHA256,
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "pixel_m": dem.PIXEL, "crs": dem.CRS, "window_cells": SIZE,
            "tpi_support": "square rounded half-width; strict complete finite support",
            "sx_method": "geo05_relieve.sx:300m:30m:7rays:15deg",
            "rasterio_version": rasterio.__version__, "gdal_version": rasterio.__gdal_version__,
            "operational": False, "stations": rows,
            "note": "The 1km scale remains the preregistered M2 input. Other scales are descriptive, not fitted."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tile", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        dem.acquire(args.tile)
    result = evaluate(args.tile, args.manifest)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
