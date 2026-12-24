"""Dry surface coupling conservative unit tests."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_surface_energy import Pack, CI
from geo_obs_h10_skin_coupled import advance


class H10Coupling(unittest.TestCase):
    def setUp(self):
        self.p = Pack(100., 0., 100.*CI*5.)
        self.met = {"air_c": -5., "dewpoint_c": -6.,
                    "pressure_hpa": 800., "wind_ms": 2.}

    def test_external_flux_once(self):
        for g in (1., 2., 4.):
            r = advance(self.p, self.met, 0., 250., g, 30.)
            self.assertTrue(r["committed"])
            self.assertLess(abs(r["mass_residual_kg_m2"]), 1e-8)
            self.assertLess(abs(r["energy_residual_j_m2"]), 1e-5)
            net = sum(r[k] for k in ("radiation_j_m2", "sensible_j_m2", "latent_j_m2",
                                      "ground_j_m2", "vapor_advected_j_m2"))
            self.assertAlmostEqual(net, r["net_external_j_m2"], places=8)
            self.assertAlmostEqual(self.p.cold-r["pack"].cold, net, places=7)
            self.assertFalse(r["operational"])

    def test_phase_limit_atomic(self):
        r = advance(self.p, self.met, 1000., 400., 2., 30.)
        self.assertEqual(r["status"], "PHASE_LIMIT")
        self.assertFalse(r["committed"])
        self.assertEqual(r["pack"], self.p)

    def test_reject_unsupported_wet_and_step(self):
        with self.assertRaises(ValueError):
            advance(Pack(100., 1., 0.), self.met, 0., 250., 2., 30.)
        with self.assertRaises(ValueError):
            advance(self.p, self.met, 0., 250., 2., 3600.)


if __name__ == "__main__":
    unittest.main()
