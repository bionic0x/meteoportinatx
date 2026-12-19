import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_wet_replay import simulate


class WetReplay(unittest.TestCase):
    def weather(self):
        return {h:(-3.,-4.,800.,3.,4.) for h in range(0,73,3)}
    def run_case(self,rad,atm,**kw):
        return simulate(rad,atm,**{"swe":100.,"t0":-5.,"albedo":.8,"cap":.02,
                                    "coefficient":.002,"dt":300,**kw})
    def test_complete_closure(self):
        r=self.run_case([(0.,250.)]*24,self.weather())
        self.assertTrue(r["complete"])
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0.)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0.,places=4)
    def test_wet_and_refreeze(self):
        rad=[(500.,350.)]+[(0.,200.)]*23
        r=self.run_case(rad,self.weather(),t0=0.,coefficient=0.)
        self.assertTrue(r["complete"])
        self.assertGreater(r["totals"]["melt"],0.)
        self.assertGreater(r["totals"]["refreeze"],0.)
        self.assertIsNotNone(r["first_wet_endstep_seconds"])
    def test_retention_and_drain(self):
        rad=[(300.,320.)]*24
        r=self.run_case(rad,self.weather(),t0=0.,coefficient=0.,cap=0.)
        self.assertTrue(r["complete"])
        self.assertGreater(r["totals"]["drain"],0.)
        self.assertAlmostEqual(r["snapshots"][-1]["liquid"],0.)
    def test_missing_stops(self):
        atm=self.weather()
        del atm[9]
        r=self.run_case([(0.,250.)]*24,atm)
        self.assertEqual(r["elapsed_seconds"],21600)
        self.assertFalse(r["complete"])
    def test_reject_bad_cap(self):
        with self.assertRaises(ValueError):
            self.run_case([(0.,250.)]*24,self.weather(),cap=1.)
