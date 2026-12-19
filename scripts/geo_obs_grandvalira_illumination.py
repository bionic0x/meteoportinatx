#!/usr/bin/env python3
"""Public-DEM-only illumination support for the exact Grandvalira 4 ha pilot.

No private optical arrays, provider credentials or ledger admission.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path

import numpy as np
from pyproj import Transformer

from geo_obs_terrain import Terrain, PINS, solar, normal_incidence, ray_horizons, classify

TIME = "2026-12-15T10:59:12.636184+00:00"
EXTENT = [390840, 4711460, 391040, 4711660]
PRODUCT = "S2C_MSIL2A_20261215T105451_N0513_R051_T31TCH_20261215T123544"
SOURCE = "f1fd37c96c8ebae9c8afb3e6eba4e8735369f39e6d45139a8c9492a401dd624a"
STATES = ("SELF_SHADOW", "CAST_SHADOW", "ILLUMINATED", "MARGINAL", "UNKNOWN", "NIGHT")


def digest(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def grid():
    x, y = np.meshgrid(np.arange(390850, 391040, 20), np.arange(4711650, 4711460, -20))
    x, y = x.ravel(), y.ravel()
    lon, lat = Transformer.from_crs(32631, 4326, always_xy=True).transform(x, y)
    return x, y, np.asarray(lon), np.asarray(lat)


def finite(v):
    return float(v) if np.isfinite(v) else None


def calculate(terrain):
    x, y, lon, lat = grid()
    e, n, u, az, el = solar(datetime.fromisoformat(TIME), lat, lon)
    z, gx, gy = terrain.slopes(lon, lat)
    if any(np.shape(a) != (100,) for a in (z, gx, gy)):
        raise ValueError("unexpected DSM support")
    inc = normal_incidence(gx, gy, e, n, u)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    aspect = (np.degrees(np.arctan2(-gx, -gy)) + 360) % 360
    aspect[np.hypot(gx, gy) < 1e-10] = np.nan
    horizons = ray_horizons(terrain, lon, lat, az, z)
    classes = {r: classify(inc, el, horizons[r]) for r in (5000, 10000)}
    counts = {str(r): {state: int(np.count_nonzero(classes[r] == state))
                       for state in STATES} for r in classes}
    if any(sum(v.values()) != 100 for v in counts.values()):
        raise ValueError("illumination cell closure")
    cells = []
    for i in range(100):
        cells.append({"row": i // 10, "col": i % 10, "x": int(x[i]), "y": int(y[i]),
                      "elevation_m": finite(z[i]), "slope_deg": finite(slope[i]),
                      "downslope_aspect_deg_true_north": finite(aspect[i]),
                      "solar_azimuth_deg": finite(az[i]), "solar_elevation_deg": finite(el[i]),
                      "cos_incidence": finite(inc[i]),
                      "horizon_5km_deg": finite(horizons[5000][i]),
                      "horizon_10km_deg": finite(horizons[10000][i]),
                      "state_5km": str(classes[5000][i]), "state_10km": str(classes[10000][i])})
    return {"schema": "geo-obs-grandvalira-public-dsm/1", "product": PRODUCT,
            "private_netcdf_sha256_reference_only": SOURCE, "tile_sensing_time": TIME,
            "crs": "EPSG:32631", "extent_m": EXTENT, "cell_spacing_m": 20,
            "cell_count": 100, "area_m2": 40000, "dem_nominal_spacing_m": 30,
            "dem_sha256": PINS, "solar_elevation_mean_deg": float(el.mean()),
            "solar_azimuth_mean_deg": float(az.mean()), "class_counts": counts,
            "known_10km_cells": 100-counts["10000"]["UNKNOWN"],
            "cells": cells, "ledger_eligible": False, "physical_validation": False,
            "attribution": "Copernicus DEM GLO-30, DLR/Airbus/ESA/EU; public AWS distribution",
            "scope": "Native DSM centre sampling; no independent 20 m terrain resolution. Geometric sun, 5/10 km sampled horizons, 2 degree ambiguity margin; no refraction, diffuse light, actual snow or cloud evidence. No private optical data."}


def self_test():
    class Flat:
        def slopes(self, lon, lat):
            return np.full(lon.shape, 2000.), np.zeros(lon.shape), np.zeros(lon.shape)

        def sample(self, lon, lat):
            return np.full(lon.shape, 2000.)

    r = calculate(Flat())
    assert len(r["cells"]) == 100
    assert r["cells"][0]["x"] == 390850 and r["cells"][0]["y"] == 4711650
    assert r["cells"][-1]["x"] == 391030 and r["cells"][-1]["y"] == 4711470
    assert r["class_counts"]["10000"]["ILLUMINATED"] == 100
    assert 23.25 < r["solar_elevation_mean_deg"] < 23.28
    assert 167.69 < r["solar_azimuth_mean_deg"] < 167.73

    class Missing(Flat):
        def sample(self, lon, lat):
            a = super().sample(lon, lat)
            a[:, -1] = np.nan
            return a

    r = calculate(Missing())
    assert r["class_counts"]["5000"]["ILLUMINATED"] == 100
    assert r["class_counts"]["10000"]["UNKNOWN"] == 100
    assert r["known_10km_cells"] == 0
    digest(r)
    print("Grandvalira exact grid, geometric sun, flat and missing horizon checks PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--dem", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.dem is None or args.out is None:
        parser.error("--dem and --out required")
    report = calculate(Terrain(args.dem))
    report["status"] = "COMPLETE_DSM_DIAGNOSTIC" if report["known_10km_cells"] == 100 else "PARTIAL_DSM_DIAGNOSTIC"
    report["sha256_receipt"] = digest(report)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    print(report["status"], report["class_counts"])
    return 0 if report["status"] == "COMPLETE_DSM_DIAGNOSTIC" else 2


if __name__ == "__main__":
    raise SystemExit(main())
