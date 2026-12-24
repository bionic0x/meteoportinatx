#!/usr/bin/env python3
"""Bounded private CMEMS PHY/WAV research pilot; no operational publication."""
import argparse
import datetime as dt
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re

from cmems_toolbox_guard import require_toolbox

BOX = (1.25, 38.95, 1.80, 39.40)  # Existing GEO-OBS-02 envelope, lon/lat.
PHY = "MEDSEA_ANALYSISFORECAST_PHY_006_013"
WAV = "MEDSEA_ANALYSISFORECAST_WAV_006_017"
# Candidate variable IDs: exact provider catalogue must confirm before acquisition.
STREAMS = {
    "currents": (PHY, "cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m", ("uo", "vo")),
    "sea_level": (PHY, "cmems_mod_med_phy-ssh_anfc_4.2km-2D_PT1H-m", ("zos",)),
    "temperature": (PHY, "cmems_mod_med_phy-temp_anfc_4.2km-2D_PT1H-m", ("thetao",)),
    "waves": (WAV, "cmems_mod_med_wav_anfc_4.2km_PT1H-i", ("VHM0", "VTPK", "VMDR", "VTM10")),
}
MAX_FILE = 8 * 1024 * 1024
MAX_ESTIMATED_MB = 64
MAX_CELLS = 5000
UNITS = {
    "uo": {"m/s", "m s-1", "m s**-1", "m s^-1"},
    "vo": {"m/s", "m s-1", "m s**-1", "m s^-1"},
    "zos": {"m"},
    "thetao": {"degrees_c", "degree_celsius", "degrees_celsius", "celsius", "degc"},
    "VHM0": {"m"}, "VTPK": {"s"}, "VTM10": {"s"},
    "VMDR": {"degree", "degrees"},
}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utc(value):
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != dt.timedelta(0):
        raise ValueError("explicit UTC required")
    return parsed


def outside_repo(path):
    root = Path(__file__).resolve().parents[1]
    if path.resolve().is_relative_to(root):
        raise ValueError("private inputs and outputs must be outside repository")


def read_plan(plan, catalogues):
    """Check exact metadata and permission references; never infer permission from access."""
    start = utc(plan["start"])
    if start.minute or start.second or start.microsecond:
        raise ValueError("hour-aligned UTC start required")
    if set(plan["streams"]) != set(STREAMS):
        raise ValueError("exact four-stream plan required")
    for key, (product, dataset, variables) in STREAMS.items():
        spec = plan["streams"][key]
        if set(spec) != {"version", "part", "catalogue_sha256", "terms_sha256",
                         "permission_reference", "private_acquisition_authorized"}:
            raise ValueError("unexpected plan keys")
        if (spec["private_acquisition_authorized"] is not True
                or not isinstance(spec["permission_reference"], str)
                or not spec["permission_reference"].strip()
                or not re.fullmatch(r"[a-f0-9]{64}", spec["terms_sha256"])
                or not re.fullmatch(r"[0-9]{6}", spec["version"])
                or not isinstance(spec["part"], str) or not spec["part"]):
            raise ValueError("missing permission or pinned version")
        raw = catalogues[product]
        if sha(raw) != spec["catalogue_sha256"]:
            raise ValueError("catalogue hash mismatch")
        products = [p for p in json.loads(raw)["products"] if p["product_id"] == product]
        if len(products) != 1:
            raise ValueError("ambiguous product")
        datasets = [d for d in products[0]["datasets"] if d["dataset_id"] == dataset]
        if len(datasets) != 1:
            raise ValueError("ambiguous dataset")
        versions = [v for v in datasets[0]["versions"] if v["label"] == spec["version"]]
        if len(versions) != 1:
            raise ValueError("pinned version missing")
        parts = [p for p in versions[0]["parts"] if p["name"] == spec["part"]]
        if len(parts) != 1:
            raise ValueError("pinned part missing")
        if not any(set(variables) <= {v["short_name"] for v in s.get("variables", [])}
                   for s in parts[0]["services"]
                   if s.get("service_name") in ("arco-geo-series", "arco-time-series")):
            raise ValueError("variables not available on a common subset service")
    return start


def dry_gate(response, variables, *, max_file=MAX_FILE, max_transfer=MAX_ESTIMATED_MB):
    status = getattr(response.status, "value", response.status)
    if status != "001" or set(response.variables or []) != set(variables):
        raise ValueError("dry run did not confirm exact variable request")
    sizes = [response.file_size, response.data_transfer_size]
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0
           for x in sizes):
        raise ValueError("unavailable size estimate")
    if sizes[0] > max_file / 1e6 or sizes[1] > max_transfer:
        raise ValueError("estimated size cap")
    return {"estimated_file_mb": sizes[0], "estimated_transfer_mb": sizes[1]}


def inspect(ds, variables, start):
    """Strict decoded data contract. Finite cells are NOT an independent wet mask."""
    import numpy as np

    dims = ("time", "latitude", "longitude")
    if any(k not in ds.coords for k in dims):
        raise ValueError("coordinates missing")
    for name, lo, hi in (("longitude", BOX[0], BOX[2]), ("latitude", BOX[1], BOX[3])):
        v = np.asarray(ds[name].values)
        if (ds[name].dims != (name,) or not v.size or not np.isfinite(v).all()
                or (v.min() < lo - 1e-6) or (v.max() > hi + 1e-6)
                or not (np.all(np.diff(v) > 0) or np.all(np.diff(v) < 0))):
            raise ValueError("invalid native spatial support")
    cells = ds.sizes["latitude"] * ds.sizes["longitude"]
    if not 0 < cells <= MAX_CELLS:
        raise ValueError("grid cap")
    times = np.asarray(ds.time.values)
    if ds.time.dims != ("time",) or times.size != 72 or times.dtype.kind != "M":
        raise ValueError("expected 72 decoded hourly samples")
    times = times.astype("datetime64[ns]")
    first = np.datetime64(start.replace(tzinfo=None), "ns")
    if (np.isnat(times).any() or times[0] < first
            or times[0] >= first + np.timedelta64(1, "h")
            or not np.all(np.diff(times) == np.timedelta64(1, "h"))):
        raise ValueError("unexpected time coverage or cadence")
    arrays = {}
    valid = {}
    for v in variables:
        if v not in ds or set(ds[v].dims) != set(dims):
            raise ValueError("unexpected variable schema (no implicit depth selection)")
        if ds[v].attrs.get("units", "").strip().lower() not in UNITS[v]:
            raise ValueError("unexpected units")
        arr = ds[v].transpose(*dims).values.astype(float)
        ok = np.isfinite(arr)
        if v in ("VHM0", "VTPK", "VTM10"):
            ok &= arr >= 0
        if v == "VMDR":
            ok &= (arr >= 0) & (arr <= 360)
        arrays[v], valid[v] = arr, ok
    if "uo" in valid and "vo" in valid:
        valid["uo"] = valid["vo"] = valid["uo"] & valid["vo"]
    weights = np.broadcast_to(np.cos(np.deg2rad(ds.latitude.values))[:, None],
                              (ds.sizes["latitude"], ds.sizes["longitude"]))
    fields = {}
    for v in variables:
        # Fixed intersection; retain per-hour total finite count and full grid denominator.
        fixed = valid[v].all(axis=0)
        series = []
        for i, t in enumerate(times):
            value = None
            if fixed.any():
                x = arrays[v][i][fixed]
                w = weights[fixed]
                if v == "VMDR":
                    a = np.deg2rad(x)
                    s, c = np.average(np.sin(a), weights=w), np.average(np.cos(a), weights=w)
                    if np.hypot(s, c) > 1e-6:
                        value = float(np.degrees(np.arctan2(s, c)) % 360)
                else:
                    value = float(np.average(x, weights=w))
            series.append({"valid_at_utc": str(t) + "Z", "value": value,
                           "status": "DIAGNOSTIC" if value is not None else "UNKNOWN",
                           "finite_eligible_cells": int(valid[v][i].sum())})
        fields[v] = {"native_units": ds[v].attrs["units"], "fixed_cells": int(fixed.sum()),
                     "fixed_cell_indices_yx": np.argwhere(fixed).tolist(),
                     "series": series}
    return {"grid_cells": cells, "latitude": ds.latitude.values.tolist(),
            "longitude": ds.longitude.values.tolist(), "fields": fields,
            "mask_status": "FINITE_DATA_PROXY_NOT_VERIFIED_WET_MASK",
            "support": "FIXED_NATIVE_CELLS_REGIONAL_NOT_COVE",
            "forecast_initialization_utc": None, "forecast_class": "ANALYSIS_OR_FORECAST_UNRESOLVED",
            "status": "DIAGNOSTIC_READ" if all(
                all(s["value"] is not None for s in f["series"]) for f in fields.values()
            ) else "UNKNOWN"}


def record_diagnostic(row, diagnostic):
    row["diagnostic"] = diagnostic
    row["variables"] = {v: ("DIAGNOSTIC_READ" if all(s["value"] is not None for s in f["series"])
                            else "UNKNOWN") for v, f in diagnostic["fields"].items()}
    row["status"] = diagnostic["status"]
    row["reason"] = "RESEARCH_ONLY" if row["status"] == "DIAGNOSTIC_READ" else "MISSING_SUPPORT"


def run(plan, catalogues, out):
    start = read_plan(plan, catalogues)
    report = {"schema": "geo-obs-marine-phy-wav/0.1", "bbox": BOX,
              "requested_start": plan["start"], "hours": 72, "plan_sha256": sha(canonical(plan)),
              "streams": {}, "ledger_eligible": False, "operational": False,
              "publication": "NONE", "restoration_verified": False}
    for key, (product, dataset, variables) in STREAMS.items():
        spec = plan["streams"][key]
        report["streams"][key] = {
            "product_id": product, "dataset_id": dataset, "version": spec["version"],
            "part": spec["part"], "catalogue_sha256": spec["catalogue_sha256"],
            "terms_sha256": spec["terms_sha256"], "status": "UNKNOWN",
            "variables": {v: None for v in variables}, "reason": "NOT_ATTEMPTED"}
    user = os.getenv("COPERNICUSMARINE_SERVICE_USERNAME")
    password = os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
    if not user or not password:
        for row in report["streams"].values():
            row["reason"] = "MISSING_MARINE_CREDENTIALS"
        return report
    try:
        report["acquisition_client"] = require_toolbox()
        import copernicusmarine
        import xarray as xr
    except (ImportError, ValueError):
        for row in report["streams"].values():
            row["reason"] = "CLIENT_UNAVAILABLE_OR_WRONG_VERSION"
        return report
    logging.disable(logging.CRITICAL)
    budget = MAX_ESTIMATED_MB
    for key, (_, dataset, variables) in STREAMS.items():
        row = report["streams"][key]
        name = key + ".nc"
        row["attempt_started_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        try:
            kwargs = dict(dataset_id=dataset, dataset_version=row["version"], dataset_part=row["part"],
                          username=user, password=password, variables=list(variables),
                          minimum_longitude=BOX[0], minimum_latitude=BOX[1],
                          maximum_longitude=BOX[2], maximum_latitude=BOX[3],
                          start_datetime=start.replace(tzinfo=None).isoformat(),
                          end_datetime=(start + dt.timedelta(hours=72, seconds=-1)).replace(tzinfo=None).isoformat(),
                          coordinates_selection_method="strict-inside", output_directory=out,
                          output_filename=name, file_format="netcdf", disable_progress_bar=True,
                          overwrite=False)
            row["dry_run"] = dry_gate(copernicusmarine.subset(**kwargs, dry_run=True), variables)
            estimate = row["dry_run"]["estimated_transfer_mb"]
            if estimate > budget:
                raise ValueError("aggregate estimated transfer cap")
            budget -= estimate  # Do not retry failed transfers or refund estimate.
            response = copernicusmarine.subset(**kwargs)
            path = out / name
            if path.is_file():
                size = path.stat().st_size
                if 0 < size <= MAX_FILE:
                    row["asset"] = {"name": name, "bytes": size, "sha256_subset": sha(path.read_bytes()),
                                    "sha256_provider_original": None}
            if getattr(response.status, "value", response.status) != "000" or "asset" not in row:
                raise ValueError("download not verified")
            with xr.open_dataset(path) as ds:
                record_diagnostic(row, inspect(ds, variables, start))
        except Exception as exc:
            row["reason"] = "ACQUISITION_OR_QC_FAILED"
            row["error_type"] = type(exc).__name__  # No credentials or raw exception text.
        finally:
            row["attempt_finished_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authenticated", action="store_true")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--catalogues", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.authenticated:
        parser.error("explicit --authenticated required")
    try:
        for path in (args.plan, args.catalogues, args.out):
            outside_repo(path)
        plan = json.loads(args.plan.read_bytes())
        cat = {p: (args.catalogues / (p + ".json")).read_bytes() for p in (PHY, WAV)}
        read_plan(plan, cat)
    except (ValueError, KeyError, TypeError, OSError):
        parser.error("invalid private plan/catalogue or path")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = run(plan, cat, args.out)
    report["captured_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    report["sha256_receipt"] = sha(canonical(report))
    (args.out / "receipt.json").write_bytes(canonical(report) + b"\n")
    print("Private diagnostic only; see receipt.json")
    return 0 if all(r["status"] == "DIAGNOSTIC_READ" for r in report["streams"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
