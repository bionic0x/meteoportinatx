"""RC4 terrain input audit: exact station coordinates, existing GEO-05 V3 rasters."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from alp_rc4 import STATIONS

LAYERS = ("V3_z.tif", "V3_tpi_1000m.tif")
CRS = "EPSG:32631"
PIXEL_M = 30.0
# A proposed review trigger, not a calibrated tolerance or automatic acceptance.
ALTITUDE_REVIEW_M = 50.0


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def assessment(station, z, tpi):
    """Keep measured station elevation separate from the model terrain."""
    row = {"station": dict(station), "dem_z_m": None, "tpi_1000m_m": None,
           "dem_minus_station_m": None, "state": "UNKNOWN",
           "approved_for_m2": False}
    if not finite(z) or not -500 < z < 9000 or not finite(tpi):
        return row
    if not finite(station.get("elevation_m")):
        return row
    delta = z - station["elevation_m"]
    row.update(dem_z_m=z, tpi_1000m_m=tpi, dem_minus_station_m=delta,
               state="ALTITUDE_REVIEW_REQUIRED" if abs(delta) > ALTITUDE_REVIEW_M
               else "SAMPLED_PENDING_REVIEW")
    return row


def verify_grid(a, b):
    """Require the same north-up metric 30 m grid and explicitly reject resampled tiles."""
    if any(str(d.crs) != CRS or d.count != 1 for d in (a, b)):
        raise ValueError("unexpected CRS or band count")
    if a.shape != b.shape or a.transform != b.transform:
        raise ValueError("terrain layers not co-registered")
    t = a.transform
    if not (math.isclose(t.a, PIXEL_M) and math.isclose(t.e, -PIXEL_M)
            and t.b == 0 and t.d == 0):
        raise ValueError("expected native 30 m UTM grid")


def sample(d, x, y):
    if not (d.bounds.left <= x < d.bounds.right and d.bounds.bottom < y <= d.bounds.top):
        return None
    v = next(d.sample([(x, y)], masked=True))[0]
    if getattr(v, "mask", False):
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def extract(dem_dir, manifest_path):
    import rasterio
    from rasterio.warp import transform

    manifest_raw = manifest_path.read_bytes()
    manifest = json.loads(manifest_raw)
    if (manifest.get("crs_trabajo") != CRS
            or manifest.get("rejillas", {}).get("V3", {}).get("dx_m") != PIXEL_M
            or 1000 not in manifest.get("parametros", {}).get("tpi_radios_m", [])
            or not manifest.get("entradas", {}).get("glo30")):
        raise ValueError("unexpected GEO-01 derivation manifest")
    paths = [dem_dir / name for name in LAYERS]
    hashes = {p.name: digest(p) for p in paths}
    rows = {}
    with rasterio.open(paths[0]) as z, rasterio.open(paths[1]) as tpi:
        verify_grid(z, tpi)
        for sid, station in sorted(STATIONS.items()):
            x, y = transform("EPSG:4326", CRS, [station["lon"]], [station["lat"]])
            row = assessment(station, sample(z, x[0], y[0]), sample(tpi, x[0], y[0]))
            row["pixel_index"] = list(z.index(x[0], y[0])) if row["dem_z_m"] is not None else None
            rows[sid] = row
    if hashes != {p.name: digest(p) for p in paths} or manifest_raw != manifest_path.read_bytes():
        raise ValueError("terrain inputs changed during extraction")
    return {"schema": "alp-rc4-station-terrain-audit/1", "operational": False,
            "dem_family_claimed_by_manifest": "Copernicus GLO-30 V3",
            "crs": CRS, "pixel_m": PIXEL_M, "tpi_radius_m": 1000,
            "sampling": "containing raster cell; no nearest POI substitution",
            "geo01_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
            "derived_raster_sha256": hashes, "stations": rows,
            "altitude_review_trigger_m": ALTITUDE_REVIEW_M,
            "provenance_status": "LOCAL_RASTER_HASHED_MANIFEST_ASSOCIATION_UNATTESTED",
            "note": "The original manifest pins raw inputs, not these derived raster bytes. "
                    "Verify their derivation before freezing a prospective M2 capture."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dem-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = extract(args.dem_dir, args.manifest)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
