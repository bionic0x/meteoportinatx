"""Offline regression for research-only MEDSEA vertical diagnostics."""
import importlib.util
from pathlib import Path
import sys
import unittest
if not all(importlib.util.find_spec(name) for name in ("numpy", "xarray")):
    raise unittest.SkipTest("Scientific dependencies absent; mandatory MEDSEA public-contract CI covers this suite")
import numpy as np
import xarray as xr
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo_obs_73_medsea_layers as m

class Layers(unittest.TestCase):
    def test_linear_boundary(self):
        self.assertAlmostEqual(m.bounded_layer([1,20,30,50],[2,40,60,100],10,25),525)
    def test_no_extrapolation(self):
        self.assertIsNone(m.bounded_layer([1,50,98],[2,3,4],0,25))
        self.assertIsNone(m.bounded_layer([1,50,98],[2,3,4],50,100))
    def test_additivity(self):
        z=[1,10,26,51,98]; q=[5,4,3,2,1]
        self.assertAlmostEqual(m.bounded_layer(z,q,1,98),sum(m.bounded_layer(z,q,a,b) for a,b in [(1,25),(25,50),(50,98)]))
    def test_invalid_depth(self):
        with self.assertRaises(ValueError): m.bounded_layer([1,50,50],[2,3,4],1,25)
    def test_crossing(self):
        self.assertAlmostEqual(m.mld(np.array([1.,10.,20.,50.]),np.array([27.,27.,27.02,27.08]),.03),25)
        self.assertTrue(np.isnan(m.mld(np.array([1.,10.,50.]),np.array([27.,27.,27.01]),.03)))
        self.assertAlmostEqual(m.mld(np.array([1.,10.,20.,50.]),np.array([27.,27.,27.02,27.08]),.01),15)
    def test_native_metrics(self):
        r=m.weighted_metrics([10,20,np.nan],[12,16,30],[1,1,1])
        self.assertEqual(r["n"],2); self.assertAlmostEqual(r["bias_m"],1)
        self.assertAlmostEqual(r["mae_m"],3); self.assertAlmostEqual(r["rmse_m"],np.sqrt(10))
        self.assertIsNone(m.weighted_metrics([np.nan],[5],[1])["bias_m"])
    def test_release_pin(self):
        self.assertEqual(m.VERSION,"202611")
        self.assertEqual(m.MLD_THRESHOLDS,(.01,.02,.03,.05))
        self.assertEqual(m.DATASETS["temperature"][0],"cmems_mod_med_phy-temp_anfc_4.2km_P1D-m")
    @unittest.skipUnless(importlib.util.find_spec("gsw"),"TEOS-10 requires gsw")
    def test_native_cell_teos(self):
        coords={"time":[0],"depth":[1.,10.,25.,50.,98.],"latitude":[39.],"longitude":[1.]}
        t=xr.DataArray(np.array([18,18,17,15,13.])[None,:,None,None],coords=coords,dims=m.DIMS)
        s=xr.full_like(t,38.)
        n=xr.DataArray(np.array([[[30.]]]),coords={k:coords[k] for k in m.SURFACE_DIMS},dims=m.SURFACE_DIMS,attrs={"units":"m","standard_name":m.MLD_STANDARD_NAME})
        r=m.diagnose(t,s,n)
        self.assertFalse(r["same_cycle_verified"]); self.assertFalse(r["operational"])
        self.assertEqual(len(r["series"][0]["n2_s2_inverse"]),4)
        self.assertIsNone(r["series"][0]["enthalpy_layers_J_m2"]["0.000000:100.000000"])
        self.assertEqual(r["series"][0]["mld"]["0.03"]["native_comparison"]["n"],1)
        self.assertEqual(set(r["series"][0]["mld"]),{"0.01","0.02","0.03","0.05"})
        self.assertFalse(r["native_definition_verified_202611"])
        with self.assertRaises(ValueError): m.diagnose(t,s,n.assign_coords(time=[1]))
        with self.assertRaises(ValueError): m.diagnose(t,s,n.assign_attrs(standard_name="not_mld"))

@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("gsw", "h5py")), "TEOS-10/HDF5 required")
class ImmutableDownstreamReplay(unittest.TestCase):
    def exercise(self, module, verifier, count):
        import hashlib
        import h5py
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as td:
            paths = [Path(td) / name for name in ("t.h5", "s.h5", "m.h5")][:count]
            for path, var, standard, unit, value in zip(
                    paths, ("thetao", "so", "mlotst"),
                    ("sea_water_potential_temperature", "sea_water_salinity",
                     "ocean_mixed_layer_thickness_defined_by_sigma_theta"),
                    ("degrees_C", "0.001", "m"), (18., 38., 20.)):
                with h5py.File(path, "w") as f:
                    for key, coord in (("time", [0., 1440.]), ("latitude", [39.]), ("longitude", [1.])):
                        ds = f.create_dataset(key, data=coord)
                        if key == "time":
                            ds.attrs["units"] = "minutes since 1900-01-01"
                            ds.attrs["calendar"] = "standard"
                    if var != "mlotst":
                        f.create_dataset("depth", data=[1., 10., 25., 50., 98.])
                    data = np.full((2, 1, 1) if var == "mlotst" else (2, 5, 1, 1), value)
                    ds = f.create_dataset(var, data=data)
                    ds.attrs["standard_name"] = standard
                    ds.attrs["units"] = unit
                    ds.attrs["_FillValue"] = -9999.
            hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            baseline = module.replay(paths, hashes)
            original = verifier.verified
            def swap(path, digest):
                raw = original(path, digest)
                path.write_bytes(b"replaced after verification")
                return raw
            with patch.object(verifier, "verified", side_effect=swap) as mocked:
                self.assertEqual(module.replay(paths, hashes), baseline)
                self.assertEqual(mocked.call_count, count)
            with self.assertRaises(ValueError):
                module.replay(paths, hashes)
            self.assertFalse(baseline["operational"])
            self.assertFalse(baseline["physical_validation"])

    def test_teos10_snapshot(self):
        import geo_obs_77_medsea_teos10_terms as terms
        self.exercise(terms, terms.support, 3)

    def test_storage_snapshot(self):
        import geo_obs_78_medsea_storage as storage
        self.exercise(storage, storage, 2)


if __name__=="__main__": unittest.main()
