"""Experimental KNMI CMOD7 reader and forward model; no extrapolation.

The table contains linear sigma0 VV, not dB. No download or provider
code execution. The caller must certify wind/direction/incidence inputs.
"""
import argparse
import hashlib
import json
import tarfile
from pathlib import Path

EXPECTED_SHA256 = "a3a690c42b28da8a5717f4f85b4ba7f9960c8164911ea8d6dd20eb50489b8c85"
SHAPE = (250, 73, 51)
RECORD_BYTES = 3723000
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024


def load_table(path):
    import numpy as np
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_ARCHIVE_BYTES:
        raise ValueError("unexpected archive size")
    if hashlib.sha256(path.read_bytes()).hexdigest() != EXPECTED_SHA256:
        raise ValueError("CMOD7 archive SHA-256 mismatch")
    tables = []
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        names = [m.name for m in members]
        if len(set(names)) != len(names):
            raise ValueError("duplicate archive member")
        for endian, dtype in (("little", "<"), ("big", ">")):
            name = f"gmf_cmod7_vv.dat_{endian}_endian"
            member = archive.getmember(name)
            if not member.isfile() or member.size != RECORD_BYTES + 8:
                raise ValueError("unexpected table member")
            with archive.extractfile(member) as f:
                raw = f.read()
            markers = np.frombuffer(raw, dtype=dtype + "i4")
            if markers[0] != RECORD_BYTES or markers[-1] != RECORD_BYTES:
                raise ValueError("invalid Fortran record")
            a = np.frombuffer(raw, dtype=dtype + "f4")[1:-1]
            tables.append(a.reshape(SHAPE, order="F"))
    if not np.array_equal(*tables) or not np.all(np.isfinite(tables[0]) & (tables[0] > 0)):
        raise ValueError("invalid or inconsistent CMOD7 values")
    return tables[0].astype(float)


def forward(table, speed, relative_angle, incidence):
    import numpy as np
    from scipy.interpolate import RegularGridInterpolator
    if table.shape != SHAPE or not np.all(np.isfinite(table) & (table > 0)):
        raise ValueError("invalid table")
    s, a, i = np.broadcast_arrays(
        np.asarray(speed, dtype=float), np.asarray(relative_angle, dtype=float),
        np.asarray(incidence, dtype=float))
    points = np.stack((s, a, i), axis=-1)
    gmf = RegularGridInterpolator(
        (np.arange(1, 251) * .2, np.arange(73) * 2.5, np.arange(16, 67)),
        table, bounds_error=False, fill_value=np.nan)
    return gmf(points.reshape(-1, 3)).reshape(s.shape)


def direction_scenarios(eastward, northward, ground_to_satellite):
    import numpy as np
    u, v, az = np.broadcast_arrays(eastward, northward, ground_to_satellite)
    flow = np.degrees(np.arctan2(u, v)) % 360
    a = np.abs((flow - az + 180) % 360 - 180)
    return np.hypot(u, v), a, 180 - a


def aggregate_db(observed, modeled, support):
    import numpy as np
    if not (observed.shape == modeled.shape == support.shape) or support.dtype.kind != "b":
        raise ValueError("inconsistent support")
    ok = support & np.isfinite(observed) & np.isfinite(modeled) & (observed > 0) & (modeled > 0)
    if not np.any(ok):
        return {"n": 0, "observed_db": None, "modeled_db": None, "residual_db": None}
    obs, pred = (float(10 * np.log10(np.mean(a[ok], dtype=float))) for a in (observed, modeled))
    return {"n": int(ok.sum()), "observed_db": obs, "modeled_db": pred, "residual_db": obs - pred}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True, type=Path)
    p.add_argument("--speed", required=True, type=float)
    p.add_argument("--relative-angle", required=True, type=float)
    p.add_argument("--incidence", required=True, type=float)
    a = p.parse_args()
    import numpy as np
    value = float(forward(load_table(a.archive), a.speed, a.relative_angle, a.incidence))
    print(json.dumps({"schema": "sar-core-cmod7-experimental-v1",
                      "sigma0_linear": value if np.isfinite(value) else None,
                      "sigma0_db": float(10 * np.log10(value)) if np.isfinite(value) else None,
                      "operational": False, "ledger_eligible": False},
                     allow_nan=False))
