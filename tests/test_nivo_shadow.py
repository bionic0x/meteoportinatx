import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nivo_shadow import classify, foehn_candidate, inversion, score


class NivoShadowTests(unittest.TestCase):
    def test_flow(self):
        self.assertEqual(classify(359, 10, 90, 1, constancy=.9), "N_MOIST_PRECIP")
        self.assertEqual(classify(90, 10, 90, 1, constancy=.1), "MIXED_FLOW")
        self.assertEqual(classify(90, 10, None, 1, constancy=.9), "UNKNOWN")

    def test_inversion_and_foehn(self):
        a = dict(station="a", z_m=1214, temperature_c=-3.7, rh_pct=90,
                 qc="PASS", source_sha256="a"*64, valid_utc="2024-01-22T06:00:00Z")
        b = dict(a, station="b", z_m=2478, temperature_c=4.9)
        self.assertAlmostEqual(inversion(a, b)["gradient_c_km"], 6.803797468, places=6)
        c = dict(a, temperature_c=2, rh_pct=45, valid_utc="2024-01-22T07:00:00Z")
        self.assertEqual(foehn_candidate(a, c, cross_barrier=True, upwind_moist=True,
                                         descending=True), "FOEHN_CANDIDATE")
        self.assertEqual(foehn_candidate(a, c, cross_barrier=None, upwind_moist=True,
                                         descending=True), "UNKNOWN")

    def test_gate(self):
        models = ("m0", "m1", "m2", "m3")
        row = dict(event="e", station="s", variable="T", unit="degC", split="HOLDOUT",
                   valid_utc="2024-01-22T06:00:00Z", freeze_utc="2024-01-22T00:00:00Z",
                   obs_available_utc="2024-01-23T00:00:00Z", qc="PASS", support="POINT_MATCHED",
                   observation_class="IN_SITU_INDEPENDENT", observed=2, m0=1, m1=3, m2=2, m3=2)
        row.update({k: "a"*64 for k in ("forcing_sha256", "initial_sha256", "prediction_sha256",
                                      "observation_sha256", "protocol_sha256")})
        keys = [("e", "s", "T", "degC", row["valid_utc"]),
                ("e2", "s", "T", "degC", row["valid_utc"])]
        result = score([row], keys, models=models)
        self.assertEqual(result["coverage"], .5)
        self.assertEqual(result["groups"][0]["scores"]["m2"]["mae"], 0)
        self.assertFalse(result["promotion"])
        self.assertEqual(score([row], keys, models=models, training_events=("e",))["eligible"], 0)
        self.assertEqual(score([dict(row, observation_class="REANALYSIS")], keys,
                               models=models)["eligible"], 0)
        with self.assertRaises(ValueError):
            score([row, row], keys, models=models)


if __name__ == "__main__":
    unittest.main()
