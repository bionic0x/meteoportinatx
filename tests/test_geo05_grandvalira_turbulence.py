import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_turbulence import flux


class TurbulenceTests(unittest.TestCase):
    def test_saturated_isothermal_zero(self):
        q=flux(0,0,800,5,0,.001)
        self.assertAlmostEqual(q["sensible_w_m2"],0)
        self.assertAlmostEqual(q["latent_w_m2"],0)

    def test_sign_and_stability_proxy(self):
        q=flux(2,1,800,5,-5,.001)
        self.assertGreater(q["sensible_w_m2"],0)
        self.assertGreater(q["latent_w_m2"],0)
        self.assertGreater(q["thermal_bulk_ri_proxy"],0)
        q=flux(-10,-20,800,5,-5,.001)
        self.assertLess(q["sensible_w_m2"],0)
        self.assertLess(q["latent_w_m2"],0)
        self.assertLess(q["thermal_bulk_ri_proxy"],0)

    def test_calm_and_roughness(self):
        q=flux(2,1,800,0,-5,.001)
        self.assertEqual(q["sensible_w_m2"],0)
        self.assertIsNone(q["thermal_bulk_ri_proxy"])
        self.assertGreater(flux(2,1,800,5,-5,.01)["sensible_w_m2"],
                           flux(2,1,800,5,-5,.0001)["sensible_w_m2"])

    def test_invalid_inputs(self):
        for args in ((1,2,800,5,-5,.001),(1,0,80,5,-5,.001),
                     (1,0,800,-5,-5,.001),(1,0,800,5,1,.001),
                     (float("nan"),0,800,5,-5,.001)):
            with self.assertRaises(ValueError):
                flux(*args)
