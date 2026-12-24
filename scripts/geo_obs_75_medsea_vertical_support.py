"""Independent offline MEDSEA vertical support audit (research only).

Do not treat matching metadata as shared-cycle proof. No provider requests,
extrapolation, interpolation across missing levels, or public raw arrays.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import unittest

import numpy as np
import geo_obs_72_pair_provenance as provenance


def require(ok, message):
    if not ok:
        raise ValueError(message)


def layer_mask(depth, valid, lo, hi):
    """Require both bracketing native nodes and all nodes between them."""
    z = np.asarray(depth, dtype=float)
    v = np.asarray(valid)
    require(z.ndim == 1 and len(z) >= 2 and np.isfinite(z).all()
            and np.all(np.diff(z) > 0) and v.ndim >= 2
            and v.shape[0] == len(z) and v.dtype.kind == "b", "invalid support")
    require(np.isfinite(lo) and np.isfinite(hi) and lo < hi, "invalid layer")
    if lo < z[0] or hi > z[-1]:
        return np.zeros(v.shape[1:], dtype=bool)
    start = int(np.searchsorted(z, lo, side="right") - 1)
    stop = int(np.searchsorted(z, hi, side="left"))
    return v[start:stop + 1].all(axis=0)


def coverage(depth, valid, native_valid):
    z = np.asarray(depth, dtype=float)
    v, n = np.asarray(valid), np.asarray(native_valid)
    require(v.ndim == 3 and n.shape == v.shape[1:]
            and n.dtype.kind == "b", "native mask shape/type")
    complete = layer_mask(z, v, z[0], z[-1])
    layers = {}
    for lo, hi in [(z[0], 25.), (25., 50.), (50., z[-1]), (0., 25.), (0., 100.)]:
        eligible = layer_mask(z, v, lo, hi)
        layers[f"{lo:.6f}:{hi:.6f}"] = dict(
            eligible=int(eligible.sum()), with_native_mld=int((eligible & n).sum()),
            fixed_full_profile_support=int((eligible & complete & n).sum()))
    return dict(level_counts=v.sum(axis=(1, 2)).tolist(),
                complete_profiles=int(complete.sum()),
                native_valid=int(n.sum()),
                native_only=int((n & ~complete).sum()),
                full_only=int((complete & ~n).sum()),
                internal_or_leading_gaps=int(((~v[:-1]) & v[1:]).sum()),
                layers=layers)


def verified(path, expected):
    return provenance.verify(path, expected)


def snapshots(paths, hashes):
    require(len(paths) == len(hashes) == 3, "three files and hashes required")
    return tuple(verified(p, h) for p, h in zip(paths, hashes))


def read_valid(dataset):
    a = np.asarray(dataset[:], dtype=float)
    require("_FillValue" in dataset.attrs, "missing fill metadata")
    fill = float(np.asarray(dataset.attrs["_FillValue"]).reshape(-1)[0])
    require(np.isfinite(fill), "unsupported fill metadata")
    require("scale_factor" not in dataset.attrs and "add_offset" not in dataset.attrs,
            "packed inputs require explicit decoder")
    return a, np.isfinite(a) & (a != fill)


def replay(paths, hashes):
    return replay_bytes(snapshots(paths, hashes), hashes)


def replay_bytes(raws, hashes):
    import h5py
    require(len(raws) == len(hashes) == 3, "three snapshots and hashes required")
    for raw, expected in zip(raws, hashes):
        require(isinstance(raw, bytes) and 0 < len(raw) <= provenance.MAX_BYTES
                and hashlib.sha256(raw).hexdigest() == expected, "source SHA mismatch")
    with h5py.File(io.BytesIO(raws[0]), "r") as t, h5py.File(io.BytesIO(raws[1]), "r") as s, h5py.File(io.BytesIO(raws[2]), "r") as m:
        for key in ("time", "latitude", "longitude", "depth"):
            require(np.array_equal(t[key][:], s[key][:]), "T/S coordinate mismatch")
            if key != "depth":
                require(np.array_equal(t[key][:], m[key][:]), "MLD coordinate mismatch")
            for attr in ("units", "calendar"):
                require(t[key].attrs.get(attr) == s[key].attrs.get(attr), "T/S coordinate metadata mismatch")
                if key != "depth":
                    require(t[key].attrs.get(attr) == m[key].attrs.get(attr), "MLD coordinate metadata mismatch")
        expected = [("thetao", t, "sea_water_potential_temperature", "degrees_C"),
                    ("so", s, "sea_water_salinity", "0.001"),
                    ("mlotst", m, "ocean_mixed_layer_thickness_defined_by_sigma_theta", "m")]
        for name, ds, standard, unit in expected:
            require(ds[name].attrs.get("standard_name") == standard and ds[name].attrs.get("units") == unit,
                    "variable contract")
        a, va = read_valid(t["thetao"])
        b, vb = read_valid(s["so"])
        n, vn = read_valid(m["mlotst"])
        z = np.asarray(t["depth"][:], float)
        shape = tuple(len(t[k]) for k in ("time", "depth", "latitude", "longitude"))
        require(a.shape == b.shape == shape and n.shape == (shape[0], *shape[2:]), "shape")
        require(np.array_equal(va, vb), "T/S masks mismatch")
        require(np.all((a[va] > -3) & (a[va] < 45)) and np.all((b[vb] > 0) & (b[vb] < 45))
                and np.all(n[vn] >= 0), "invalid physical ranges")
        rows = [coverage(z, va[i] & vb[i], vn[i]) for i in range(shape[0])]
        # Common support for temporal differences must be fixed across dates.
        joint = coverage(z, (va & vb).all(axis=0), vn.all(axis=0))
        keys = ("source", "bulletin_date", "bulletin_type", "field_type", "Conventions", "institution")
        metadata_equal = all(t.attrs.get(k) is not None and t.attrs[k] == s.attrs.get(k)
                             and t.attrs[k] == m.attrs.get(k) for k in keys)
        return dict(schema="medsea-vertical-support/1", source_sha256=list(hashes),
                    shape=list(shape), depth_m=z.tolist(), times=rows, common_all_times=joint,
                    declared_metadata_equal=bool(metadata_equal), same_cycle_verified=False,
                    physical_validation=False, operational=False, calibration_eligible=False)


class Tests(unittest.TestCase):
    def setUp(self):
        self.z = np.array([1., 10., 20., 30., 50., 70., 98.])
        self.v = np.ones((7, 1, 3), dtype=bool)
        self.v[4:, 0, 1] = False
        self.v[2, 0, 2] = False

    def test_exact_and_bracket(self):
        np.testing.assert_array_equal(layer_mask(self.z, self.v, 1., 25.), [[True, True, False]])
        np.testing.assert_array_equal(layer_mask(self.z, self.v, 30., 50.), [[True, False, True]])

    def test_out_of_bounds(self):
        self.assertFalse(layer_mask(self.z, self.v, 0., 25.).any())
        self.assertFalse(layer_mask(self.z, self.v, 50., 100.).any())

    def test_invalid_depth(self):
        with self.assertRaises(ValueError):
            layer_mask(self.z[::-1], self.v, 1., 25.)

    def test_no_interpolation_through_gap(self):
        self.assertFalse(layer_mask(self.z, self.v, 10., 30.)[0, 2])

    def test_native_intersection(self):
        r = coverage(self.z, self.v, np.ones((1, 3), bool))
        self.assertEqual(r["complete_profiles"], 1)
        self.assertEqual(r["native_only"], 2)
        self.assertEqual(r["internal_or_leading_gaps"], 1)

    def test_native_missing(self):
        r = coverage(self.z, self.v, np.zeros((1, 3), bool))
        self.assertEqual(r["full_only"], 1)
        self.assertEqual(r["layers"]["1.000000:25.000000"]["with_native_mld"], 0)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--files", nargs=3, type=Path)
    p.add_argument("--sha256", nargs=3)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if not (args.files and args.sha256 and args.out):
        p.error("--files, --sha256, --out required (temperature, salinity, native MLD)")
    result = replay(args.files, args.sha256)
    raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    with args.out.open("xb") as stream:
        stream.write(raw)
    print(json.dumps({"sha256": hashlib.sha256(raw).hexdigest(),
                      "status": "VERTICAL_SUPPORT_REPLAY", "operational": False}))
