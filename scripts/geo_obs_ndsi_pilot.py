#!/usr/bin/env python3
"""Pinned Grandvalira pilot: radiometry-constrained NDSI diagnostic, no ledger admission."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

OUTPUT = "f1fd37c96c8ebae9c8afb3e6eba4e8735369f39e6d45139a8c9492a401dd624a"
CONTRAST = "da75a0b97473a8bc4f8b100016735beac41e90e137257b24f0875d3e7a1a48b8"
BANDS = {"B03": "21cd1fc09142b84a36194502615b9cbd7d51543d46f99faf7a851090203b8b20",
         "B11": "a91a950954a1af59dfd1a1c12220ca3cc1503c88f7e91372b87b334e90aab70e",
         "SCL": "e5a20cf84fcb898916c105cffc326f84b7d3a447977a5b3c1bce003421b88cd5"}
FILL = -32768
SCL_ALLOWED = (4, 5, 11)
PRODUCT = "S2C_MSIL2A_20261215T105451_N0513_R051_T31TCH_20261215T123544"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def band_sha(array):
    return sha(np.asarray(array, dtype="<i4").tobytes(order="C"))


def check_contrast(raw):
    doc = json.loads(raw)
    claimed = doc.pop("sha256_receipt", None)
    if claimed != CONTRAST or sha(canonical(doc)) != CONTRAST:
        raise ValueError("unverified contrast receipt")
    if (doc["status"] != "EXACT_CONTRAST" or doc["output_sha256"] != OUTPUT or
        doc["product"] != PRODUCT or doc["ledger_eligible"] is not False):
        raise ValueError("wrong pilot")
    assets = doc["assets"]
    rad = assets["product_xml"]["radiometry"]
    if rad["boa_quantification_value"] != 10000 or rad["boa_add_offset"] != {"B03": -1000, "B11": -1000}:
        raise ValueError("unexpected source radiometry")
    for band, expected in BANDS.items():
        comp = assets[band]["comparison"]
        method = "native_dn" if band == "SCL" else "harmonized_reflectance_times_10000"
        if (assets[band]["status"] != "WINDOW_READ" or comp["status"] != "EXACT_MATCH" or
            comp["expected_output_sha256_int32_le"] != expected or method not in comp["exact_matches"] or
            comp["candidate_sha256_int32_le"][method] != expected):
            raise ValueError("native contrast incomplete")
    return doc


def blocks(array):
    a = np.asarray(array)
    if a.shape != (20, 20):
        raise ValueError("wrong 10m output grid")
    return a.reshape(10, 2, 10, 2).transpose(0, 2, 1, 3)


def calculate(green, swir, scl, thresholds=()):
    g = blocks(green)
    b = blocks(swir)
    c = blocks(scl)
    if not np.all(b == b[:, :, :1, :1]) or not np.all(c == c[:, :, :1, :1]):
        raise ValueError("native 20m support not replicated")
    # Already harmonized reflectance * 10000 in this exact output.
    # Do NOT subtract the native SAFE offset a second time.
    b = b[:, :, 0, 0].astype(float)
    c = c[:, :, 0, 0]
    green_ok = np.all(np.isfinite(g) & (g != FILL) & (g >= 0), axis=(2, 3))
    swir_ok = np.isfinite(b) & (b != FILL) & (b >= 0)
    scl_ok = np.isin(c, SCL_ALLOWED)
    rho_g = g.astype(float).mean(axis=(2, 3)) / 10000
    rho_s = b / 10000
    den = rho_g + rho_s
    valid = green_ok & swir_ok & scl_ok & np.isfinite(den) & (den > 0)
    values = np.full((10, 10), np.nan)
    np.divide(rho_g - rho_s, den, out=values, where=valid)
    if np.any(np.abs(values[valid]) > 1 + 1e-12):
        raise ValueError("NDSI out of bounds")
    def stat(mask):
        v = values[mask]
        return {"cells": int(v.size), "mean": float(v.mean()) if v.size else None,
                "median": float(np.median(v)) if v.size else None,
                "min": float(v.min()) if v.size else None, "max": float(v.max()) if v.size else None,
                "ge_0_4_cells": int(np.count_nonzero(v >= .4))}
    result = {"native_support_m": 20, "working_resolution_m": 20,
            "total_cells": 100, "total_area_m2": 40000,
            "valid_area_m2": int(valid.sum()) * 400, "valid_coverage_pct": float(valid.sum()),
            "invalid_green_cells": int((~green_ok).sum()), "invalid_swir_cells": int((~swir_ok).sum()),
            "excluded_scl_cells": int((~scl_ok).sum()), "nonpositive_denominator_cells": int((den <= 0).sum()),
            "metrics": stat(valid), "by_scl": {str(k): stat(valid & (c == k)) for k in SCL_ALLOWED}}
    if thresholds:
        if any(not np.isfinite(t) or not -1 <= t <= 1 for t in thresholds):
            raise ValueError("invalid fixed threshold")
        snow = valid & (c == 11)
        rows = []
        for t in thresholds:
            index = valid & (values >= t)
            both = int((snow & index).sum())
            scl_only = int((snow & ~index).sum())
            ndsi_only = int((index & ~snow).sum())
            neither = int((valid & ~snow & ~index).sum())
            rows.append(dict(threshold=t, both=both, scl_only=scl_only, ndsi_only=ndsi_only,
                             neither=neither, valid_cells=int(valid.sum()),
                             jaccard=both/(both+scl_only+ndsi_only) if both+scl_only+ndsi_only else None))
        result["scl_agreement_sensitivity"] = rows
        result["scl_agreement_note"] = "Agreement of two non-independent classifications; no truth labels or threshold selection."
    return result


def audit(nc, contrast, thresholds=()):
    import h5py
    # Size and exact hash pin protect against a different job/grid or encoding.
    if nc.stat().st_size != 27554 or contrast.stat().st_size > 65536:
        raise ValueError("unexpected evidence file size")
    raw = nc.read_bytes()
    if sha(raw) != OUTPUT:
        raise ValueError("not original pinned NetCDF")
    evidence = check_contrast(contrast.read_bytes())
    with h5py.File(nc, "r") as f:
        arrays = {}
        for band, expected in BANDS.items():
            ds = f[band]
            if ds.shape != (1, 20, 20) or ds.dtype.kind not in "iu":
                raise ValueError("unexpected band shape or encoding")
            a = ds[0]
            if band_sha(a) != expected:
                raise ValueError("band bytes differ from native contrast")
            arrays[band] = a
    report = {"schema": "geo-obs-ndsi-pilot/0.1", "status": "RADIOMETRIC_DIAGNOSTIC_ONLY",
              "ledger_eligible": False, "qa_audited": False, "physical_validation": False,
              "product": PRODUCT, "output_sha256": OUTPUT, "contrast_receipt_sha256": CONTRAST,
              "native_sensing_tile_utc": evidence["assets"]["tile_xml"]["tile_sensing_time"],
              "source_native_resolution_m": {"B03": 10, "B11": 20, "SCL": 20},
              "crs": "EPSG:32631", "extent_m": [390840, 4711460, 391040, 4711660],
              "method": "mean aligned 2x2 B03 reflectance then ratio with native 20m B11; SCL 4/5/11 only",
              "license_review": "pending", "threshold_note": "0.4 exploratory only, not a snow truth or FSC estimate",
              "clipping_note": "clipped and unclipped native candidates indistinguishable on this AOI",
              "diagnostic": calculate(arrays["B03"], arrays["B11"], arrays["SCL"], thresholds=thresholds)}
    report["sha256_receipt"] = sha(canonical(report))
    return report


def self_test():
    g = np.full((20, 20), 6000, dtype=np.int16)
    b = np.full((20, 20), 2000, dtype=np.int16)
    c = np.full((20, 20), 11, dtype=np.int16)
    assert np.isclose(calculate(g, b, c)["metrics"]["mean"], .5, rtol=0, atol=1e-12)
    g[:2, :2] = FILL
    c[2:4, :2] = 9
    g[4:6, :2] = 0
    b[4:6, :2] = 0
    r = calculate(g, b, c)
    assert r["metrics"]["cells"] == 97 and r["valid_area_m2"] == 38800
    empty = calculate(np.zeros((20, 20)), np.zeros((20, 20)), np.full((20, 20), 11))
    assert empty["metrics"]["mean"] is None and empty["valid_area_m2"] == 0
    b[0, 0] = 10
    try:
        calculate(g, b, c)
    except ValueError:
        pass
    else:
        raise AssertionError("unmatched 20m support accepted")
    print("NDSI 20m reflectance, QA, denominator and support regression PASS")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--nc", type=Path)
    p.add_argument("--contrast", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not all((a.nc, a.contrast, a.out)):
        p.error("original --nc, --contrast and new --out required")
    report = audit(a.nc, a.contrast)
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
