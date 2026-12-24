"""Research QC for RTC raster; unlabeled legacy products never become certified dual-pol."""
import argparse
import hashlib
import json
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 4_000_000


def verify(path, expected):
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError("RTC file size")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    if h.hexdigest() != expected:
        raise ValueError("RTC original SHA-256 mismatch")


def candidate_support(vv, dem, angle, flags):
    import numpy as np
    if not (vv.shape == dem.shape == angle.shape == flags.shape):
        raise ValueError("different raster shapes")
    if not np.isin(flags, [0, 1, 2, 3]).all():
        raise ValueError("unexpected terrain flag")
    positive = np.isfinite(vv) & (vv > 0)
    acute = np.isfinite(angle) & (angle > 0) & (angle < 90)
    valid = positive & np.isfinite(dem) & acute & (flags == 0)
    return valid, dict(total=int(vv.size), flag_counts={str(k): int((flags == k).sum()) for k in range(4)},
                       zero_power=int((vv == 0).sum()), nonpositive_or_invalid=int((~positive).sum()),
                       nonacute_or_invalid=int((~acute).sum()), eligible_candidate=int(valid.sum()))


def ratio_db(vv, vh, support):
    import numpy as np
    if not (vv.shape == vh.shape == support.shape) or support.dtype.kind != "b":
        raise ValueError("different or invalid support")
    valid = support & np.isfinite(vv) & np.isfinite(vh) & (vv > 0) & (vh > 0)
    out = np.full(vv.shape, np.nan, dtype=float)
    out[valid] = 10 * (np.log10(vv[valid].astype(float)) - np.log10(vh[valid].astype(float)))
    return out, valid


def audit(path, sha):
    import rasterio
    verify(path, sha)
    with rasterio.open(path) as src:
        if src.count != 4 or src.width * src.height > MAX_PIXELS or src.crs is None:
            raise ValueError("unexpected legacy VV roster or grid")
        if any(src.descriptions):
            raise ValueError("legacy-only candidate; use named-band native manifest for labeled product")
        vv, dem, angle, flags = src.read()
        _, receipt = candidate_support(vv, dem, angle, flags)
        receipt.update(source_sha256=sha, shape=[src.height,src.width],
                       crs=src.crs.to_string(), band_descriptions=list(src.descriptions),
                       nodata=src.nodata, labels_status="CANDIDATE_ORDER_ONLY",
                       proposed_order=["RTC_VV_linear", "elevation", "localIncidenceAngle", "layoverShadowMask"],
                       mask_status="CANDIDATE_EXCLUDE_NONZERO", vh_available=False,
                       native_band_manifest_required=True, noise_floor_verified=False,
                       physical_validation=False, operational=False)
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raster", required=True, type=Path)
    p.add_argument("--sha256", required=True)
    a = p.parse_args()
    print(json.dumps(audit(a.raster,a.sha256),sort_keys=True,allow_nan=False))
