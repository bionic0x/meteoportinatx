import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_snowpack_observations import initialize, replay_sample


class TestObservationInit(unittest.TestCase):
    def setUp(self):
        self.row = dict(piste_id="p", kind="instrumental", qc="PASS",
                        representativeness="direct_piste_sample", source="synthetic test",
                        observation_id="test", observed_at="2026-12-17T00:00:00Z",
                        available_at="2026-12-17T01:00:00Z", depth_cm=30,
                        solid_density_kg_m3=400, depth_uncertainty_cm=2,
                        density_uncertainty_kg_m3=20, liquid_mm=0, liquid_uncertainty_mm=0)
        self.cutoff = "2026-12-17T02:00:00Z"

    def test_conversion(self):
        result = initialize([self.row], "p", self.cutoff)
        self.assertEqual(result["state"], [120, 0, .3])
        self.assertAlmostEqual(result["swe_bounds_mm"][0], 106.4)
        self.assertAlmostEqual(result["swe_bounds_mm"][1], 134.4)
        self.assertFalse(result["whole_piste_representative"])

    def test_no_density_no_state(self):
        self.row.pop("solid_density_kg_m3")
        self.assertIsNone(initialize([self.row], "p", self.cutoff)["state"])

    def test_ice_and_liquid_must_fit_measured_layer(self):
        self.row.update(depth_cm=100, solid_density_kg_m3=917, liquid_mm=500)
        result = initialize([self.row], "p", self.cutoff)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(result["state"])

    def test_saturated_pore_volume_is_accepted(self):
        # 0.5 m3 of ice plus 0.5 m3 of water exactly fills a 1 m layer.
        self.row.update(depth_cm=100, solid_density_kg_m3=458.5, liquid_mm=500)
        result = initialize([self.row], "p", self.cutoff)
        self.assertEqual(result["state"], [458.5, 500, 1])

    def test_future_availability(self):
        self.row["available_at"] = "2026-12-17T03:00:00Z"
        self.assertIsNone(initialize([self.row], "p", self.cutoff)["state"])

    def test_stale(self):
        self.assertIsNone(initialize([self.row], "p", "2026-12-19T00:00:00Z")["state"])

    def test_no_spatial_transfer(self):
        self.assertIsNone(initialize([self.row], "other", self.cutoff)["state"])
        self.row["representativeness"] = "off_piste"
        self.assertIsNone(initialize([self.row], "p", self.cutoff)["state"])

    def test_ambiguous(self):
        self.assertIsNone(initialize([self.row, self.row], "p", self.cutoff)["state"])

    def test_operator_not_instrument(self):
        self.row["kind"] = "operator_report"
        self.assertIsNone(initialize([self.row], "p", self.cutoff)["state"])

    def test_sample_replay(self):
        f = {"t": -5, "tw": -6, "pr": 1, "rad": 0, "machine": None}
        self.row["available_at"] = "2026-12-17T00:05:00Z"
        result = replay_sample([self.row], "p", "2026-12-17T00:10:00Z",
                               ["2026-12-17T01:00:00Z"], [f])
        self.assertAlmostEqual(result["series"][0][0], 121)

    def test_no_implicit_spinup(self):
        result = replay_sample([self.row], "p", "2026-12-17T01:10:00Z",
                               ["2026-12-17T02:00:00Z"], [None])
        self.assertIsNone(result["series"])
