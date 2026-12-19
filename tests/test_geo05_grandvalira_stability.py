import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_turbulence import stability_factor, stability_update, stability_summary


class StabilityTests(unittest.TestCase):
    def test_domain_and_neutral(self):
        self.assertEqual(stability_factor(0),1)
        self.assertLess(stability_factor(.1),1)
        self.assertGreater(stability_factor(-.1),1)
        for ri in (None, float("nan"), -.21, .21, True):
            self.assertIsNone(stability_factor(ri))

    def test_paired_support(self):
        names=("sensible_w_m2","latent_w_m2","vapor_mass_kg_m2_s")
        s={"paired":0,"excluded":0,"factor_sum":0.,
           **{prefix+k:0. for prefix in ("neutral_","candidate_") for k in names}}
        q=dict(zip(names,(10.,-5.,-.0001)))
        stability_update(s,{**q,"thermal_bulk_ri_proxy":.1})
        stability_update(s,{**q,"thermal_bulk_ri_proxy":None})
        r=stability_summary(s,2)
        self.assertEqual(r["paired"],1)
        self.assertEqual(r["excluded"],1)
        self.assertEqual(r["neutral_sensible_w_m2"],10)
        self.assertAlmostEqual(r["candidate_latent_w_m2"],-5*stability_factor(.1))
        with self.assertRaises(ValueError):
            stability_summary(s,3)

    def test_no_paired_data_is_null(self):
        r=stability_summary({"paired":0,"excluded":4,"factor_sum":0.},4)
        self.assertIsNone(r["factor_sum"])
