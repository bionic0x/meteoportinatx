import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_cadi_dynamic_enthalpy import simulate,validate,flux,SIGMA,DURATION


class DynamicTests(unittest.TestCase):
    def test_equilibrium(self):
        rows=[(0.,100.,0.,0.,SIGMA*273.15**4,0.)]*24
        for dt in (120,300):
            d=simulate(rows,10.,0.,.8,.002,.05,dt)
            self.assertEqual(d["status"],"COMPLETE")
            self.assertEqual(d["last_completed_s"],DURATION)
            self.assertEqual(d["last_swe_kg_m2"],10.)
            self.assertEqual(d["melt"],0.)

    def test_terminal_guard(self):
        rows=[(0.,100.,0.,1500.,SIGMA*273.15**4,0.)]*24
        d=simulate(rows,.1,0.,.5,.002,.05,120)
        self.assertEqual(d["status"],"MELT_DOMAIN_BOUNDARY")
        self.assertEqual(d["boundary_bracket_s"],[0,120])
        self.assertEqual(d["last_completed_s"],0)
        self.assertEqual(d["last_ice_kg_m2"],.1)
        self.assertEqual(d["melt"],0.)

    def test_missing_and_precipitation(self):
        with self.assertRaises(ValueError):
            validate([])
        with self.assertRaises(ValueError):
            validate([(0.,100.,0.,0.,300.,.1)]*24)
        with self.assertRaises(ValueError):
            simulate([(0.,100.,0.,0.,300.,0.)]*24,10.,0.,.8,.002,.05,100)

    def test_flux_and_conservation(self):
        self.assertEqual(flux(0,100,3,0,800,.002),(0.,0.))
        rows=[(4.,80.,2.,50.,310.,0.)]*24
        d=simulate(rows,20.,-5.,.8,.002,.05,120)
        self.assertEqual(d["status"],"COMPLETE")
        self.assertLess(abs(d["mass_residual"]),1e-9)
        self.assertLess(abs(d["energy_residual"]),1e-5)
        self.assertLessEqual(d["last_liquid_kg_m2"],.05*d["last_swe_kg_m2"]+1e-10)
