"""Research-only native Copernicus GLO-30 replay for the frozen 672 OSM candidates."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import urllib.request

from baqueira_subgrid_dem_shadow import archive, checked, ASSETS, ASSET_SHA
from arome_wcs_north_west_shadow import capture, PARENT, RETRY, ROSTER, MISSING

# Exact size and SHA-256 of the existing immutable Drive originals.
TILES = {
    0: ("Copernicus_DSM_COG_10_N42_00_E000_00_DEM", 42815280,
        "5eaed2f61e759d502b945e1f01a130eb88dd4d047ffa1d44dac6f49c0fc00c8f"),
    1: ("Copernicus_DSM_COG_10_N42_00_E001_00_DEM", 42615978,
        "dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad"),
}
EXPECTED = {"ax": 141, "baqueira": 531}
DOMAINS = {"ax": "haute-ariege", "baqueira": "aran"}
GRIDS = {"001": .01, "0025": .025}


def sha_file(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_original(path, pin):
    _, size, digest = pin
    if path.stat().st_size != size or sha_file(path) != digest:
        raise ValueError("GLO-30 original identity")


def acquire_exact(path, pin):
    """Optional one-request mirror read, no credentials, redirects or retries."""
    name, size, _ = pin
    url = f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
    with urllib.request.urlopen(url, timeout=90) as response:
        if response.geturl() != url or response.status != 200:
            raise ValueError("unexpected DEM response")
        n = 0
        with path.open("xb") as f:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                n += len(block)
                if n > size:
                    raise ValueError("DEM byte bound")
                f.write(block)
    verify_original(path, pin)


def validate_roster(domains):
    rows = []
    ids = set()
    for site, count in EXPECTED.items():
        assets = domains[site]["assets"]
        if len(assets) != count:
            raise ValueError("candidate count")
        for a in assets:
            i, y, x = a["osm_id"], a["lat"], a["lon"]
            if not isinstance(i, str) or not i.startswith("node/") or i in ids:
                raise ValueError("candidate identity")
            if not (math.isfinite(y) and math.isfinite(x) and 42 <= y < 43 and 0 <= x < 2):
                raise ValueError("candidate outside pinned tile domain")
            ids.add(i)
            rows.append((site, i, y, x))
    return sorted(rows)


def valid_z(z):
    return math.isfinite(z) and -500 < z < 9000


def raster_contract(src, west):
    t = src.transform
    if (src.crs is None or src.crs.to_epsg() != 4326 or src.count != 1
            or src.driver != "GTiff" or t.b != 0 or t.d != 0
            or not 0 < t.a <= 1/2400 + 1e-10 or not 0 < -t.e <= 1/2400 + 1e-10):
        raise ValueError("native GLO-30 geometry")
    b = src.bounds
    if max(abs(b.left-west), abs(b.right-west-1),
           abs(b.bottom-42), abs(b.top-43)) > .002:
        raise ValueError("unexpected GLO-30 tile extent")
    return {"shape": [src.height, src.width], "bounds": list(b),
            "pixel_deg": [t.a, -t.e], "crs": "EPSG:4326",
            "nodata": float(src.nodata) if src.nodata is not None and math.isfinite(src.nodata) else None}


def sample(src, y, x):
    import numpy as np
    from rasterio.windows import Window

    r, c = src.index(x, y)
    if not (0 <= r < src.height and 0 <= c < src.width):
        return {"state": "UNKNOWN", "reason": "OUTSIDE_NATIVE_RASTER", "z_m": None}
    a = src.read(1, window=Window(c, r, 1, 1), masked=True)
    v = a[0, 0]
    if np.ma.is_masked(v) or not valid_z(float(v)):
        return {"state": "UNKNOWN", "reason": "NODATA_OR_INVALID", "z_m": None}
    cx, cy = src.xy(r, c)
    local_range = None
    if 1 <= r < src.height-1 and 1 <= c < src.width-1:
        w = src.read(1, window=Window(c-1, r-1, 3, 3), masked=True)
        if not np.ma.getmaskarray(w).any() and all(valid_z(float(z)) for z in w.ravel()):
            local_range = float(w.max()-w.min())
    return {"state": "SAMPLED_NATIVE_DSM", "z_m": float(v),
            "pixel_row_col": [r, c], "pixel_center_lat_lon": [cy, cx],
            "local_3x3_range_m": local_range}


def nearest_wcs(field, y, x, spacing):
    if field is None:
        return None
    coords, vals = field["coords"], field["values"]
    if not coords or len(coords) != len(vals):
        raise ValueError("WCS grid geometry")
    cy, cx = min(coords, key=lambda a: ((a[0]-y)**2 + ((a[1]-x)*math.cos(math.radians(y)))**2, a))
    if abs(cy-y) > spacing/2+1e-7 or abs(cx-x) > spacing/2+1e-7:
        return None
    z = vals[coords.index((cy, cx))]
    if not valid_z(z):
        return None
    return {"cell": [cy, cx], "native_terrain_m": z}


def replay(paths):
    import rasterio

    with archive(ASSETS) as z:
        domains = json.loads(checked(z.read("receipt.json"), ASSET_SHA))["domains"]
    assets = validate_roster(domains)
    native = capture(PARENT, ROSTER)
    retry = capture(RETRY, MISSING)
    if set(native) != ROSTER-MISSING or set(native)&set(retry):
        raise ValueError("WCS original roster")
    native.update(retry)
    if any((d,g,"terrain") not in native for d in DOMAINS.values() for g in GRIDS):
        raise ValueError("missing native terrain witness")
    rows = []
    tiles = {}
    with ExitStack() as stack:
        rasters = {}
        for west, pin in TILES.items():
            verify_original(paths[west], pin)
            src = stack.enter_context(rasterio.open(paths[west]))
            tiles[str(west)] = {"name": pin[0], "bytes": pin[1], "sha256": pin[2],
                                **raster_contract(src, west)}
            rasters[west] = src
        for site, ident, y, x in assets:
            west = math.floor(x)
            h = sample(rasters[west], y, x)
            row = {"site": site, "osm_id": ident, "lat": y, "lon": x,
                   "tile_west": west, "dem": h, "models": {}}
            for g, spacing in GRIDS.items():
                m = nearest_wcs(native[(DOMAINS[site],g,"terrain")], y,x,spacing)
                if m is None or h["z_m"] is None:
                    row["models"][g] = {"state":"UNKNOWN","delta_dsm_minus_native_m":None}
                else:
                    row["models"][g] = {"state":"DIAGNOSTIC_ONLY", **m,
                                       "delta_dsm_minus_native_m": h["z_m"]-m["native_terrain_m"]}
            rows.append(row)
    summary = {}
    for site in EXPECTED:
        subset = [r for r in rows if r["site"]==site]
        d = {"candidates":len(subset), "dem_valid":sum(r["dem"]["z_m"] is not None for r in subset)}
        for g in GRIDS:
            values = [r["models"][g]["delta_dsm_minus_native_m"] for r in subset
                      if r["models"][g]["delta_dsm_minus_native_m"] is not None]
            d[g] = {"common_support":len(values), "unknown":len(subset)-len(values),
                    "mae_m":statistics.mean(map(abs,values)) if values else None,
                    "bias_m":statistics.mean(values) if values else None,
                    "max_abs_m":max(map(abs,values)) if values else None}
        summary[site] = d
    return {"schema":"geo05-glo30-672-shadow/1","operational":False,
            "source_inventory":ASSETS[0],"inventory_sha256":ASSET_SHA,
            "wcs_source_artifacts":[PARENT[0], RETRY[0]], "tiles":tiles,
            "rasterio_version":rasterio.__version__, "gdal_version":rasterio.__gdal_version__,
            "candidate_count":len(rows),"summary":summary,"rows":rows,
            "note":"Native DSM pixel containing each OSM coordinate; not surveyed equipment height. "
                   "Nominal model cell support only; differences are descriptive, not a compatible-datum proof. "
                   "No thermal correction, hydraulic assignment, extrapolation or production promotion."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tile-west", type=Path, required=True)
    p.add_argument("--tile-east", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--download", action="store_true")
    a = p.parse_args()
    paths = {0:a.tile_west, 1:a.tile_east}
    if a.download:
        for west, pin in TILES.items():
            acquire_exact(paths[west], pin)
    result = replay(paths)
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result,f,sort_keys=True,allow_nan=False,indent=2)
        f.write("\n")
    print(json.dumps({"candidate_count":result["candidate_count"],"summary":result["summary"]},allow_nan=False))


if __name__ == "__main__":
    main()
