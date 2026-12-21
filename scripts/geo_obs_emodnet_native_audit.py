#!/usr/bin/env python3
"""Private native EMODnet GeoTIFF evidence audit; no provider access or resampling."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

BOX = (1.42, 39.06, 1.64, 39.22)  # Existing Portinatx WCS envelope, west/south/east/north.
STEP = 1 / 960  # 1/16 arc minute, documented DTM angular resolution.
MAX_BYTES = 16 * 1024 * 1024
MAX_CELLS = 100000


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def bounded_bytes(path):
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("empty or oversized evidence")
    return raw


def evidence(plan, raw, metadata, terms):
    """Check byte identity and explicit operator attestations, not legal/vertical proof."""
    if set(plan) != {"raster_sha256", "metadata_sha256", "terms_sha256", "coverage_id",
                     "product_version", "vertical_datum", "units", "sign_convention",
                     "private_acquisition_authorized", "source_url", "permission_reference"}:
        raise ValueError("unexpected evidence plan keys")
    for key, blob in (("raster_sha256", raw), ("metadata_sha256", metadata), ("terms_sha256", terms)):
        if not blob or plan[key] != digest(blob):
            raise ValueError("evidence byte mismatch")
    if (plan["private_acquisition_authorized"] is not True
            or plan["coverage_id"] != "emodnet__mean"
            or plan["vertical_datum"] not in ("LAT", "MSL")
            or plan["units"] != "m" or plan["sign_convention"] != "negative_below_datum"
            or not all(isinstance(plan[k], str) and plan[k].strip()
                       for k in ("product_version", "permission_reference"))
            or not plan["source_url"].startswith("https://ows.emodnet-bathymetry.eu/wcs?")):
        raise ValueError("missing exact product/vertical/permission attestation")


def inspect(raw):
    """Read embedded geometry from bytes; sidecars, reprojection and resampling prohibited."""
    import numpy as np
    from rasterio.io import MemoryFile

    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("raster byte cap")
    with MemoryFile(raw) as mem, mem.open() as ds:
        if ds.driver != "GTiff" or ds.count != 1 or ds.dtypes[0] not in ("float32", "float64"):
            raise ValueError("expected numeric single-band GeoTIFF")
        if ds.crs is None or ds.crs.to_epsg() != 4326:
            raise ValueError("embedded EPSG:4326 required")
        t = ds.transform
        if not all(math.isfinite(x) for x in (t.a, t.b, t.c, t.d, t.e, t.f)):
            raise ValueError("nonfinite affine")
        if (abs(t.b) > 1e-12 or abs(t.d) > 1e-12 or t.a <= 0 or t.e >= 0
                or abs(t.a - STEP) > 1e-8 or abs(-t.e - STEP) > 1e-8):
            raise ValueError("unexpected native angular step or non-north-up grid")
        if not 0 < ds.width * ds.height <= MAX_CELLS:
            raise ValueError("decoded cell cap")
        pixel_semantics = ds.tags().get("AREA_OR_POINT")
        if pixel_semantics not in ("Area", "Point"):
            raise ValueError("pixel semantics unresolved")
        bounds = tuple(ds.bounds)
        # Native cell snapping may shift each edge by up to one grid step.
        if any(abs(a-b) > STEP + 1e-8 for a,b in zip(bounds, BOX)):
            raise ValueError("native actual bounds incompatible with request envelope")
        if ds.scales[0] != 1 or ds.offsets[0] != 0:
            raise ValueError("packed/scaled raster requires a separate contract")
        if ds.units[0] not in (None, "", "m", "metre", "meter"):
            raise ValueError("unexpected embedded band units")
        arr = ds.read(1, masked=True)
        a = np.asarray(arr.data, dtype=float)
        invalid = np.ma.getmaskarray(arr) | ~np.isfinite(a) | (a < -11000) | (a > 9000)
        below = ~invalid & (a < 0)
        above = ~invalid & (a >= 0)
        nodata = ds.nodata
        return {"sha256_subset": digest(raw), "bytes": len(raw), "driver": ds.driver,
                "width": ds.width, "height": ds.height, "crs": ds.crs.to_string(),
                "affine_gdal_corner": [t.c, t.a, t.b, t.f, t.d, t.e],
                "actual_bounds_wsen": list(bounds), "requested_bounds_wsen": list(BOX),
                "edge_delta_deg": [a-b for a,b in zip(bounds, BOX)],
                "pixel_semantics": pixel_semantics, "native_step_deg": [t.a, -t.e],
                "nodata": float(nodata) if nodata is not None and math.isfinite(nodata) else None,
                "nodata_declared": nodata is not None, "band_unit": ds.units[0],
                "below_datum_cells": int(below.sum()), "nonnegative_cells": int(above.sum()),
                "invalid_cells": int(invalid.sum()),
                "minimum_signed_value_m_under_attestation": float(a[below].min()) if below.any() else None,
                "mask_status": "BELOW_DATUM_PROXY_NOT_INDEPENDENT_WET_MASK",
                "quality_source_layers": "NOT_PROVIDED",
                "geometry_status": "NATIVE_GEOMETRY_READ"}


def audit(plan, raw, metadata, terms):
    report = {"schema": "geo-obs-emodnet-native/0.1",
              "audited_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "operational": False, "ledger_eligible": False, "restoration_verified": False,
              "water_depth_at_valid_time": None, "provider_original_tile_sha256": None,
              "status": "UNKNOWN"}
    try:
        evidence(plan, raw, metadata, terms)
        report["evidence_plan_sha256"] = digest(canonical(plan))
        report["vertical_datum_operator_attestation"] = plan["vertical_datum"]
        report["product_version_operator_attestation"] = plan["product_version"]
        report["metadata_sha256"] = digest(metadata)
        report["terms_sha256"] = digest(terms)
        report["diagnostic"] = inspect(raw)
        report["status"] = ("GEOMETRY_DIAGNOSTIC_ONLY" if report["diagnostic"]["below_datum_cells"]
                            else "UNKNOWN")
    except Exception as exc:
        report["error_type"] = type(exc).__name__
        report["reason"] = "EVIDENCE_OR_NATIVE_GEOMETRY_REJECTED"
    report["sha256_receipt"] = digest(canonical(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("raster", "metadata", "terms", "plan", "out"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if any(p.resolve().is_relative_to(root) for p in (args.raster,args.metadata,args.terms,args.plan,args.out)):
        parser.error("private evidence and receipt must be outside repository")
    try:
        plan = json.loads(bounded_bytes(args.plan))
        raw, meta, terms = [bounded_bytes(p) for p in (args.raster,args.metadata,args.terms)]
        report = audit(plan, raw, meta, terms)
        with args.out.open("xb") as f:
            f.write(canonical(report)+b"\n")
    except (OSError, ValueError, TypeError):
        parser.error("invalid private evidence or existing receipt path")
    print("EMODnet " + report["status"] + "; not a coastal prediction")
    return 0 if report["status"] == "GEOMETRY_DIAGNOSTIC_ONLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
