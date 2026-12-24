"""Synthetic boundary and conservation tests for conditional phase equilibrium."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_surface_energy import Pack
from geo_obs_h10_equilibrium_phase import advance, enthalpy


class Equilibrium(unittest.TestCase):
    def setUp(self):
        self.met={"air_c":0.,"dewpoint_c":0.,"pressure_hpa":800.,"wind_ms":0.}

    def test_warming_then_melt(self):
        p=Pack(100.,0.,1000.)
        q=advance(p,self.met,800.,400.,2.,30.)
        self.assertTrue(q["committed"])
        self.assertGreater(q["pack"].liquid,0.)
        self.assertEqual(q["pack"].cold,0.)
        self.assertAlmostEqual(enthalpy(q["pack"])-enthalpy(p),q["net_external_j_m2"])
        self.assertLess(abs(q["mass_residual_kg_m2"]),1e-8)

    def test_cooling_refreezes(self):
        p=Pack(100.,.001,0.)
        q=advance(p,self.met,0.,200.,2.,300.)
        self.assertTrue(q["committed"])
        self.assertEqual(q["pack"].liquid,0.)
        self.assertGreater(q["pack"].cold,0.)
        self.assertAlmostEqual(enthalpy(q["pack"])-enthalpy(p),q["net_external_j_m2"])

    def test_complete_melt_abstains(self):
        p=Pack(.001,0.,0.)
        q=advance(p,self.met,1000.,500.,2.,300.)
        self.assertFalse(q["committed"])
        self.assertEqual(q["pack"],p)

    def test_wet_vapor_consistency(self):
        p=Pack(100.,1.,0.)
        met={"air_c":2.,"dewpoint_c":-2.,"pressure_hpa":800.,"wind_ms":2.}
        q=advance(p,met,800.,400.,2.,30.)
        self.assertTrue(q["committed"])
        self.assertEqual(q["vapor_phase"],"LIQUID")
        self.assertLess(abs(q["energy_residual_j_m2"]),1e-5)
        self.assertLess(abs(q["mass_residual_kg_m2"]),1e-8)


if __name__=="__main__":
    unittest.main()
