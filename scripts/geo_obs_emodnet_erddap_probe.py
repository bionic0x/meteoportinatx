#!/usr/bin/env python3
"""Private versioned EMODnet DTM 2024 NetCDF subset; separate from WCS GeoTIFF."""
import argparse
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import urllib.parse
import urllib.request

DATASET = "bathymetry_dtm_2024"
DOI = "10.12770/cf51df64-56f9-4a99-b1aa-36b8d7b743a1"
ROOT = "https://erddap.emodnet.eu/erddap/"
INFO = ROOT + "info/" + DATASET + "/index.json"
VARS = ("elevation", "value_count", "cdi_index", "interpolation_flag",
        "stdev", "elevation_min", "elevation_max")
# Strictly inside the existing Portinatx WCS envelope, native DTM 2024 cell centres.
LAT = (23098, 23250)
LON = (35923, 36133)
BOX = (1.42, 39.06, 1.64, 39.22)
STEP = 1 / 960
MAX_BYTES = 16 * 1024 * 1024
ATTRIBUTION = "EMODnet Digital Bathymetry (DTM 2024), EMODnet Bathymetry Consortium, DOI " + DOI


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def data_url():
    selection = f"[{LAT[0]}:1:{LAT[1]}][{LON[0]}:1:{LON[1]}]"
    return ROOT + "griddap/" + DATASET + ".nc?" + urllib.parse.quote(
        ",".join(v + selection for v in VARS), safe=",")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx private research/0.1"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("unexpected response")
        raw = response.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("response cap")
    return raw


def check_metadata(raw):
    table = json.loads(raw)["table"]
    keys = ("Row Type", "Variable Name", "Attribute Name", "Value")
    positions = [table["columnNames"].index(k) for k in keys]
    attrs = {}
    variables = set()
    for row in table["rows"]:
        kind, var, key, value = (row[i] for i in positions)
        if kind == "attribute":
            if (var, key) in attrs:
                raise ValueError("duplicate metadata attribute")
            attrs[var, key] = str(value)
        elif kind == "variable":
            variables.add(var)
    if not set(VARS) <= variables:
        raise ValueError("required variables absent")
    g = "NC_GLOBAL"
    if (DOI not in attrs[g, "references"]
            or attrs[g, "grid_mapping_epsg_code"] != "EPSG:4326"
            or "redistributed for free" not in attrs[g, "license"].lower()
            or "lowest astronomical tide" not in attrs["elevation", "long_name"].lower()
            or "negative values for bathymetric depths" not in attrs["elevation", "comment"].lower()
            or attrs["elevation", "units"] != "m"
            or attrs["latitude", "units"] != "degrees_north"
            or attrs["longitude", "units"] != "degrees_east"
            or attrs["interpolation_flag", "flag_meaning"] != "not_interpolated interpolated"):
        raise ValueError("version, terms, datum or variable metadata mismatch")
    for axis in ("lat", "lon"):
        if abs(float(attrs[g, "geospatial_" + axis + "_resolution"]) - STEP) > 1e-10:
            raise ValueError("native grid spacing mismatch")
    return {"dataset_id": DATASET, "doi": DOI, "vertical_datum": "LAT",
            "sign_convention": "negative_below_datum", "crs": "EPSG:4326",
            "licence_metadata": "FREE_REDISTRIBUTION_NOT_NAVIGATION"}


def inspect(ds):
    import numpy as np

    for axis, origin, indexes in (("latitude", 15 + STEP/2, LAT),
                                  ("longitude", -36 + STEP/2, LON)):
        expected = origin + np.arange(indexes[0], indexes[1]+1)*STEP
        if (axis not in ds.coords or ds[axis].dims != (axis,)
                or ds[axis].shape != expected.shape
                or not np.allclose(ds[axis].values, expected, rtol=0, atol=1e-8)):
            raise ValueError("native cell centres mismatch")
    if any(v not in ds or ds[v].dims != ("latitude", "longitude") for v in VARS):
        raise ValueError("incomplete or misaligned variables")
    e = ds["elevation"]
    if (e.attrs.get("units") != "m"
            or "lowest astronomical tide" not in e.attrs.get("long_name", "").lower()):
        raise ValueError("decoded datum/units mismatch")
    for v in ("stdev", "elevation_min", "elevation_max"):
        if ds[v].attrs.get("units") != "m":
            raise ValueError("decoded units mismatch")
    a = e.values.astype(float)
    flag = ds["interpolation_flag"].values.astype(float)
    count = ds["value_count"].values.astype(float)
    cdi = ds["cdi_index"].values.astype(float)
    std = ds["stdev"].values.astype(float)
    low = ds["elevation_min"].values.astype(float)
    high = ds["elevation_max"].values.astype(float)
    finite = np.isfinite(a) & (a >= -11000) & (a <= 9000)
    below = finite & (a < 0)
    not_interp = below & (flag == 0)
    interp = below & (flag == 1)
    count_ok = np.isfinite(count) & (count > 0) & (count == np.floor(count))
    cdi_ok = np.isfinite(cdi) & (cdi >= 0) & (cdi == np.floor(cdi))
    std_ok = np.isfinite(std) & (std >= 0)
    range_ok = np.isfinite(low) & np.isfinite(high) & (low <= a) & (a <= high)
    eligible = not_interp & count_ok & cdi_ok & std_ok & range_ok
    return {"grid_shape": list(a.shape), "cells": int(a.size),
            "below_lat_cells": int(below.sum()), "nonnegative_cells": int((finite & ~below).sum()),
            "invalid_elevation_cells": int((~finite).sum()),
            "below_lat_not_interpolated": int(not_interp.sum()),
            "below_lat_interpolated": int(interp.sum()),
            "below_lat_flag_unknown": int((below & ~(interp | not_interp)).sum()),
            "quality_candidate_cells": int(eligible.sum()),
            "cdi_mapping_resolved": False,
            "minimum_elevation_lat_m": float(a[below].min()) if below.any() else None,
            "mask_status": "BELOW_DATUM_PROXY_NOT_INDEPENDENT_WET_MASK",
            "status": "QUALITY_DIAGNOSTIC_ONLY" if below.any() else "UNKNOWN"}


def run(out, terms, permission_reference, fetch=get):
    """No synthetic substitution: one metadata and at most one exact subset request."""
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"schema": "geo-obs-emodnet-erddap/0.1", "started_at_utc": utc(),
              "dataset_id": DATASET, "attribution": ATTRIBUTION, "bbox_wsen": BOX,
              "permission_reference": permission_reference, "terms_sha256": sha(terms),
              "assets": [], "status": "UNKNOWN", "operational": False,
              "ledger_eligible": False, "restoration_verified": False,
              "provider_original_tile_sha256": None, "water_depth_at_valid_time": None}
    (out / "terms-original").write_bytes(terms)
    try:
        for name, url in (("catalogue.json", INFO), ("subset.nc", data_url())):
            raw = fetch(url)
            if not 0 < len(raw) <= MAX_BYTES:
                raise ValueError("response cap")
            (out / name).write_bytes(raw)
            report["assets"].append({"name": name, "url": url, "bytes": len(raw), "sha256": sha(raw)})
            if name == "catalogue.json":
                report["metadata"] = check_metadata(raw)
            else:
                import xarray as xr
                with xr.open_dataset(io.BytesIO(raw), engine="scipy") as ds:
                    report["diagnostic"] = inspect(ds)
                report["status"] = report["diagnostic"]["status"]
    except Exception as exc:
        report["error_type"] = type(exc).__name__
        report["reason"] = "ACQUISITION_OR_QC_FAILED"
    report["finished_at_utc"] = utc()
    report["sha256_receipt"] = sha(canonical(report))
    (out / "receipt.json").write_bytes(canonical(report)+b"\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--authorized", action="store_true")
    p.add_argument("--terms", type=Path, required=True)
    p.add_argument("--terms-sha256", required=True)
    p.add_argument("--permission-reference", required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    if (not args.authorized or not args.permission_reference.strip()
            or any(x.resolve().is_relative_to(root) for x in (args.out, args.terms))):
        p.error("explicit private authorization and paths outside repository required")
    with args.terms.open("rb") as f:
        terms = f.read(MAX_BYTES + 1)
    if not 0 < len(terms) <= MAX_BYTES or sha(terms) != args.terms_sha256:
        p.error("exact archived terms required")
    result = run(args.out, terms, args.permission_reference)
    print("EMODnet ERDDAP " + result["status"] + "; research only")
    return 0 if result["status"] == "QUALITY_DIAGNOSTIC_ONLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
