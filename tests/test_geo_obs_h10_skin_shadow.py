import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from geo_obs_h10_skin_shadow import CONDUCTANCE, skin


class H10SkinShadow(unittest.TestCase):
    def setUp(self):
        self.met = {"air_c": -5., "dewpoint_c": -6.,
                    "pressure_hpa": 800., "wind_ms": 2.}

    def test_subfreezing_root(self):
        for g in CONDUCTANCE:
            r = skin(-5., self.met, 0., 250., g)
            self.assertEqual(r["status"], "DRY_SKIN_ROOT")
            self.assertLess(r["skin_c"], 0.)
            self.assertLess(abs(r["residual_w_m2"]), 1e-7)
            self.assertFalse(r["operational"])

    def test_phase_limit_is_not_melt(self):
        r = skin(-5., self.met, 1000., 400., 2.)
        self.assertEqual(r["skin_c"], 0.)
        self.assertGreater(r["potential_excess_w_m2"], 0.)
        self.assertEqual(r["status"], "PHASE_LIMIT")
        self.assertNotIn("melt_kg_m2", r)

    def test_invalid_support(self):
        for v in (None, math.nan, 1., -51.):
            with self.assertRaises(ValueError):
                skin(v, self.met, 0., 250., 2.)
        with self.assertRaises(ValueError):
            skin(-5., self.met, -1., 250., 2.)

    def test_unbracketed_is_unknown(self):
        met = {"air_c": -90., "dewpoint_c": -95.,
               "pressure_hpa": 800., "wind_ms": 100.}
        r = skin(-50., met, 0., 0., 1.)
        self.assertEqual(r["status"], "UNKNOWN_ROOT_OUTSIDE_DOMAIN")
        self.assertIsNone(r["skin_c"])


if __name__ == "__main__":
    unittest.main()
