"""Mandatory stdlib spatial tests plus optional heavy NetCDF/spectral regressions."""
import copy
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from geo_obs_spatial_operator import compare, fixture, occurrence, self_test as operator_test  # noqa: E402
from geo_obs_ndsi_scl_audit import aggregate, SOURCE  # noqa: E402
from geo_obs_cmems_sst_replay import expected_axis  # noqa: E402


class SpatialOperatorTests(unittest.TestCase):
    def test_operator_contract(self):
        operator_test()

    def test_missing_is_not_zero(self):
        p=fixture()
        p["observation"]["cells"][0].update(value=None,usable=False)
        r=compare(p)
        self.assertEqual(r["joint_coverage_eligible_pct"],75)
        self.assertEqual(r["metrics"]["observation_mean"],100)
        self.assertFalse(r["ledger_eligible"])

    def test_fsc_and_lst_not_interchangeable(self):
        p=fixture()
        p["forecast"]["quantity_support"]="surface_skin_temperature"
        with self.assertRaises(ValueError):
            compare(p)

    def test_unknown_forward_model(self):
        p=fixture()
        p["forecast"]["forward_model_status"]="MISSING"
        self.assertIsNone(compare(p)["metrics"])

    def test_distributed_swe_not_fsc(self):
        r=occurrence([(1,0),(1,20)],5)
        self.assertEqual(r["scenario_occurrence_pct"],50)
        self.assertEqual(r["measurement"],"POTENTIAL_SNOW_OCCURRENCE_NOT_FSC")
        p=copy.deepcopy(fixture())
        p["forecast"]["measurement"]=r["measurement"]
        with self.assertRaises(ValueError):
            compare(p)

    def test_frozen_original_aggregate(self):
        r=aggregate((ROOT/SOURCE).read_bytes())
        self.assertEqual(r["cross_counts"],{"both":3,"scl_only":31,"ndsi_only":0,"neither":66})
        self.assertAlmostEqual(r["jaccard"],3/34)
        self.assertEqual(r["status"],"ARCHIVED_AGGREGATE_NOT_NEW_REPLAY")

    def test_frozen_marine_grid(self):
        lat=expected_axis("latitude")
        lon=expected_axis("longitude")
        self.assertEqual((len(lat),len(lon)),(54,66))
        self.assertAlmostEqual(lat[1]-lat[0],1/120)
        self.assertAlmostEqual(lon[1]-lon[0],1/120)


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("numpy","xarray","scipy","h5py")),
                     "Heavy NetCDF/spectral dependencies are optional in general regression; dedicated replay required")
class OptionalSpatialReplayTests(unittest.TestCase):
    def test_ndsi_threshold_sensitivity(self):
        from geo_obs_ndsi_scl_audit import self_test
        self_test()

    def test_marine_full_synthetic_disk_replay(self):
        from geo_obs_cmems_sst_replay import self_test
        self_test()


if __name__=="__main__":
    unittest.main()
