import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_solid_snow_input import deposit,step,replay,CI,LF
from geo05_grandvalira_liquid_retention import advance,state


class SolidInputTests(unittest.TestCase):
    def test_analytic_dry_mixing(self):
        m,e,d=deposit(25.,-25*5*CI,3.,-8.,6.,-2.)
        self.assertEqual(m,34.)
        self.assertEqual(e,-161*CI)
        self.assertAlmostEqual(state(m,e)[2],-161/34)
        self.assertEqual(d["natural_mass"],3.)
        self.assertEqual(d["produced_mass"],6.)

    def test_cold_snow_refreezes_liquid(self):
        m,e,d=deposit(25.,.5*LF,6.,-10.,0.,0.)
        self.assertEqual(m,31.)
        self.assertAlmostEqual(d["mix_refreeze"],6*10*CI/LF)
        self.assertAlmostEqual(state(m,e)[1],.5-6*10*CI/LF)

    def test_zero_snow_exact_equivalence(self):
        a,b,d=advance(25.,.5*LF,80.,.01,.1,4.,.05,120)
        x,y,c=step(25.,.5*LF,80.,.01,.1,4.,.05,120,natural_mass=0.,natural_temp=-10.,produced_mass=0.,produced_temp=0.)
        self.assertEqual((a,b),(x,y))
        self.assertEqual(d,{k:c[k] for k in d})

    def test_origin_does_not_change_physics(self):
        self.assertEqual(deposit(25.,-100000.,2.,-5.,3.,-5.)[:2],deposit(25.,-100000.,5.,-5.,0.,-5.)[:2])

    def test_missing_and_invalid(self):
        for mass,temp in ((-1.,-5.),(1.,1.),(float("nan"),-5.),(1.,None)):
            with self.assertRaises(ValueError):
                deposit(25.,0.,mass,temp,0.,0.)
        with self.assertRaises(ValueError):
            deposit(0.,0.,1.,-5.,0.,0.)

    def test_replay_closure(self):
        d=replay()
        self.assertFalse(d["operational"])
        self.assertEqual(len(d["scenarios"]),10)
        self.assertLess(d["checks"]["mass"],1e-8)
        self.assertLess(d["checks"]["energy"],1e-5)
        for cap in (.02,.05):
            a=d["scenarios"][f"mixed_cold;cap={cap:g}"]["120s"]
            self.assertAlmostEqual(a["final_swe_kg_m2"],34.)
            self.assertAlmostEqual(a["final_temp_c"],-161/34)
            self.assertIsNone(a["remaining_mass_by_origin"])
