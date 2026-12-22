"""MEDSEA native interface gradients; research only, no extrapolation."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import unittest
import numpy as np
import geo_obs_75_medsea_vertical_support as support


def gradients(z, t, s, valid, latitude):
    z, t, s, v = map(np.asarray, (z, t, s, valid))
    support.require(t.shape == s.shape == v.shape and t.ndim == 4 and
                    v.dtype.kind == 'b' and t.shape[1] == len(z) and
                    np.isfinite(z).all() and np.all(np.diff(z) > 0), 'shape/depth')
    w = np.broadcast_to(np.cos(np.deg2rad(latitude))[:, None], t.shape[2:])
    support.require(np.isfinite(w).all() and (w > 0).all(), 'latitude weights')
    fixed = v.all(axis=0)
    complete = fixed.all(axis=0)
    rows = []
    for i, dz in enumerate(np.diff(z)):
        eligible = fixed[i] & fixed[i+1]
        row = dict(depth_mid_m=float((z[i]+z[i+1])/2), cells=int(eligible.sum()),
                   full_cells=int(complete.sum()), series=[])
        for a,b in zip(t,s):
            dt, ds = (a[i+1]-a[i])/dz, (b[i+1]-b[i])/dz
            def mean(x, mask):
                if not mask.any():
                    return None
                support.require(np.isfinite(x[mask]).all(), 'invalid gradient')
                return float(np.average(x[mask], weights=w[mask]))
            row['series'].append(dict(dtheta_ddepth=mean(dt,eligible), dso_ddepth=mean(ds,eligible),
                                      dtheta_full=mean(dt,complete), dso_full=mean(ds,complete)))
        rows.append(row)
    return rows


def replay(paths, hashes):
    import h5py
    raws = support.snapshots(paths, hashes)
    checked = support.replay_bytes(raws, hashes)
    with h5py.File(io.BytesIO(raws[0]), "r") as t, h5py.File(io.BytesIO(raws[1]), "r") as s:
        a, va = support.read_valid(t['thetao'])
        b, vb = support.read_valid(s['so'])
        rows = gradients(t['depth'][:], a, b, va & vb, t['latitude'][:])
    return dict(schema='medsea-native-gradients/1', source_sha256=list(hashes),
                rows=rows, declared_metadata_equal=checked['declared_metadata_equal'],
                same_cycle_verified=False, physical_validation=False, operational=False,
                density_decomposition=False, derivative_direction='positive_down',
                temporal_support='fixed_per_interface_all_dates')


class Tests(unittest.TestCase):
    def test_support(self):
        z = np.array([1., 3., 7.])
        t = np.broadcast_to(np.array([20., 18., 14.])[None,:,None,None], (2,3,1,3)).copy()
        s = 40 - t/10
        v = np.ones(t.shape,bool)
        v[0,2,0,1] = False
        v[1,1,0,2] = False
        rows = gradients(z,t,s,v,[40.])
        self.assertEqual([r['cells'] for r in rows], [2,1])
        self.assertEqual([r['full_cells'] for r in rows], [1,1])
        for r in rows:
            for x in r['series']:
                self.assertAlmostEqual(x['dtheta_ddepth'],-1.)
                self.assertAlmostEqual(x['dso_ddepth'],.1)

    def test_no_support(self):
        a=np.ones((1,2,1,1))
        self.assertIsNone(gradients([1.,2.],a,a,np.zeros(a.shape,bool),[40.])[0]['series'][0]['dtheta_ddepth'])

    def test_replay_survives_path_replacement_after_verification(self):
        import h5py
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as td:
            paths = [Path(td) / name for name in ("t.h5", "s.h5", "m.h5")]
            for path, var, standard, unit, value in zip(
                    paths, ("thetao", "so", "mlotst"),
                    ("sea_water_potential_temperature", "sea_water_salinity",
                     "ocean_mixed_layer_thickness_defined_by_sigma_theta"),
                    ("degrees_C", "0.001", "m"), (18., 38., 20.)):
                with h5py.File(path, "w") as f:
                    for key, coord in (("time", [0.]), ("latitude", [39.]), ("longitude", [1.])):
                        f.create_dataset(key, data=coord)
                    if var != "mlotst":
                        f.create_dataset("depth", data=[1., 10., 25., 50., 98.])
                    data = np.full((1, 1, 1) if var == "mlotst" else (1, 5, 1, 1), value)
                    ds = f.create_dataset(var, data=data)
                    ds.attrs["standard_name"] = standard
                    ds.attrs["units"] = unit
                    ds.attrs["_FillValue"] = -9999.
            hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            baseline = replay(paths, hashes)
            original = support.verified
            def swap(path, digest):
                raw = original(path, digest)
                path.write_bytes(b"replaced after verification")
                return raw
            with patch.object(support, "verified", side_effect=swap) as mocked:
                self.assertEqual(replay(paths, hashes), baseline)
                self.assertEqual(mocked.call_count, 3)
            with self.assertRaises(ValueError):
                replay(paths, hashes)

    def test_bad_depth(self):
        a=np.ones((1,2,1,1))
        with self.assertRaises(ValueError):
            gradients([2.,1.],a,a,np.ones(a.shape,bool),[40.])


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--files',nargs=3,type=Path)
    p.add_argument('--sha256',nargs=3)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if not (a.files and a.sha256 and a.out):
        p.error('three files, hashes and output required')
    raw=json.dumps(replay(a.files,a.sha256),sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    with a.out.open('xb') as f:
        f.write(raw)
    print(json.dumps(dict(status='NATIVE_GRADIENT_REPLAY',sha256=hashlib.sha256(raw).hexdigest(),operational=False)))
