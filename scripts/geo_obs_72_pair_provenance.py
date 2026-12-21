"""Offline audit of paired MEDSEA inputs; never infers a shared model cycle.

Exact archive bytes are caller supplied. No provider, network or secret access.
Only the caller's private workspace should receive the resulting metadata.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

MAX_BYTES = 8 * 1024 * 1024
KEYS = ("source", "bulletin_date", "bulletin_type", "field_type", "institution", "Conventions")
COORDS = ("time", "depth", "latitude", "longitude")


def clean(value):
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    return value.strip() if isinstance(value, str) and value.strip() else None


def metadata(t, s):
    left = {key: clean(t.get(key)) for key in KEYS}
    right = {key: clean(s.get(key)) for key in KEYS}
    missing = [key for key in KEYS if left[key] is None or right[key] is None]
    differences = [key for key in KEYS if left[key] is not None and right[key] is not None and left[key] != right[key]]
    # Even identical labels are not evidence of the same model initialization,
    # revision, analysis cycle or assimilation window.
    state = "DECLARED_METADATA_MISMATCH" if differences else "UNRESOLVED_CYCLE"
    return dict(status=state, temperature=left, salinity=right,
                missing=missing, differences=differences,
                same_cycle_verified=False, physical_validation=False,
                operational=False, calibration_eligible=False)


def verify(path, expected):
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("invalid expected SHA-256")
    with path.open("rb") as f:
        data = f.read(MAX_BYTES+1)
    if not 0 < len(data) <= MAX_BYTES or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("archive size or SHA-256 mismatch")
    return data


def audit(t_path, s_path, t_sha, s_sha):
    return audit_bytes(verify(t_path, t_sha), verify(s_path, s_sha), t_sha, s_sha)


def audit_bytes(t_raw, s_raw, t_sha, s_sha):
    import io
    import h5py
    import numpy as np
    # Open the exact checked bytes rather than re-opening mutable paths.
    for raw, expected in ((t_raw, t_sha), (s_raw, s_sha)):
        if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES or hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("archive size or SHA-256 mismatch")
    with h5py.File(io.BytesIO(t_raw), "r") as t, h5py.File(io.BytesIO(s_raw), "r") as s:
        out = metadata(t.attrs, s.attrs)
        coord_equal = {}
        for name in COORDS:
            a,b = t[name],s[name]
            coord_equal[name] = (a.ndim == b.ndim == 1 and a.shape == b.shape and
                                 np.array_equal(a[:], b[:]) and bool(np.isfinite(a[:]).all()) and
                                 clean(a.attrs.get("units")) is not None and
                                 clean(a.attrs.get("units")) == clean(b.attrs.get("units")))
        for key in ("calendar",):
            coord_equal["time"] &= (clean(t["time"].attrs.get(key)) is not None and
                                    clean(t["time"].attrs.get(key)) == clean(s["time"].attrs.get(key)))
        coord_equal["depth"] &= clean(t["depth"].attrs.get("positive")) == clean(s["depth"].attrs.get("positive")) == "down"
        if not all(coord_equal.values()):
            raise ValueError("coordinate contract failed")
        dims = tuple(len(t[x]) for x in COORDS)
        if any(n <= 0 for n in dims) or any(np.any(np.diff(t[x][:].astype(float)) <= 0) for x in COORDS):
            raise ValueError("invalid coordinate order")
        if t["thetao"].shape != dims or s["so"].shape != dims:
            raise ValueError("dimension contract failed")
        for ds, var, standard, allowed_units in (
                (t, "thetao", {"sea_water_potential_temperature"}, {"degrees_c", "degree_celsius"}),
                (s, "so", {"sea_water_salinity","sea_water_practical_salinity"}, {"0.001","1e-3","1e-03","psu","1"})):
            d = ds[var]
            if tuple(d.dims[i][0].name for i in range(4)) != tuple("/"+k for k in COORDS):
                raise ValueError("dimension scale contract failed")
            unit = clean(d.attrs.get("units"))
            if clean(d.attrs.get("standard_name")) not in standard or unit is None or unit.lower() not in allowed_units:
                raise ValueError("variable metadata contract failed")
        def valid(d):
            a = d[:]
            low,high = float(np.asarray(d.attrs["valid_min"]).item()), float(np.asarray(d.attrs["valid_max"]).item())
            if not np.isfinite([low,high]).all() or not low < high:
                raise ValueError("invalid variable bounds")
            mask = np.isfinite(a) & (a >= low) & (a <= high)
            for attr in ("_FillValue","missing_value"):
                if attr in d.attrs:
                    for v in np.asarray(d.attrs[attr]).ravel():
                        mask &= a != v
            return mask
        mt,ms=valid(t["thetao"]),valid(s["so"])
        together=mt & ms
        out.update(temperature_sha256=t_sha,salinity_sha256=s_sha,
                   coordinate_equal=coord_equal,dimensions=dict(zip(COORDS,dims)),
                   identical_valid_masks=bool(np.array_equal(mt,ms)),
                   complete_cells_by_time=together.all(axis=1).sum(axis=(1,2)).astype(int).tolist(),
                   complete_cells_all_times=int(together.all(axis=(0,1)).sum()),
                   salinity_standard_name=clean(s["so"].attrs.get("standard_name")),
                   salinity_semantics="REQUIRES_PROVIDER_CONFIRMATION",
                   provider_cycle_required=True)
        return out


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--temperature", required=True, type=Path)
    p.add_argument("--salinity", required=True, type=Path)
    p.add_argument("--temperature-sha", required=True)
    p.add_argument("--salinity-sha", required=True)
    a=p.parse_args()
    print(json.dumps(audit(a.temperature,a.salinity,a.temperature_sha,a.salinity_sha),sort_keys=True,allow_nan=False))
