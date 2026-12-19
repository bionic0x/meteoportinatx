import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_ifs72_precip_wet_replay import witness_intervals,simulate
from alp_surface_energy import SIGMA


class PrecipWetTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"tp":[float(i),0.],"sf":[.5*i,0.]} for i in range(25)]
        self.w={"totals_mm":{"snow":12.,"non_snow":12.,"total":24.},
                "intervals":[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.5,"non_snow_mm":.5,"total_mm":1.} for i in range(24)]}
        self.rad=[(0.,SIGMA*268.15**4/.99)]*24
        self.atm={i:(-5.,-5.,800.,0.,0.) for i in range(0,73,3)}

    def test_exact_joint_witness(self):
        self.assertEqual(witness_intervals(self.w,self.rows),[(.5,.5)]*24)

    def test_cumulative_violation_not_just_total(self):
        w=copy.deepcopy(self.w)
        w["intervals"][0].update(snow_mm=.4,total_mm=.9)
        w["intervals"][1].update(snow_mm=.6,total_mm=1.1)
        with self.assertRaises(ValueError):
            witness_intervals(w,self.rows)

    def test_negative_or_shifted_interval(self):
        w=copy.deepcopy(self.w)
        w["intervals"][0].update(snow_mm=-.1)
        with self.assertRaises(ValueError):
            witness_intervals(w,self.rows)
        w=copy.deepcopy(self.w)
        w["intervals"][0]["end_h"]=4
        with self.assertRaises(ValueError):
            witness_intervals(w,self.rows)

    def test_complete_replay_and_mass_transfer(self):
        for dt in (120,300):
            d=simulate(self.rad,self.atm,witness_intervals(self.w,self.rows),"AIR_CAPPED",dt)
            self.assertTrue(d["complete"])
            self.assertAlmostEqual(d["totals"]["natural_mass"],12.)
            self.assertAlmostEqual(d["totals"]["rain"],12.)
            self.assertLess(abs(d["mass_residual_kg_m2"]),1e-8)
            self.assertLess(abs(d["energy_residual_j_m2"]),1e-4)

    def test_shared_integrator_equivalence(self):
        from alp_h10_ifs72_precipitation_snow import simulate as canonical
        p=witness_intervals(self.w,self.rows)
        for mode in ("AIR_CAPPED","ZERO_C"):
            v=simulate(self.rad,self.atm,p,mode,300)
            q=canonical(self.rad,self.atm,self.w["intervals"],mode="assume_liquid_at_0c",
                        dt=300,cap=.05,snow_temperature_mode=mode)
            self.assertEqual(v["totals"],q["totals"])
            self.assertEqual(v["final_swe_mm"],q["snapshots"][-1]["swe"])
    def test_gap_no_unconsumed_precipitation(self):
        atm={0:self.atm[0],3:self.atm[3]}
        d=simulate(self.rad,atm,witness_intervals(self.w,self.rows),"ZERO_C",120)
        self.assertFalse(d["complete"])
        self.assertEqual(d["elapsed_seconds"],10800)
        self.assertAlmostEqual(d["totals"]["natural_mass"],.5)
        self.assertAlmostEqual(d["totals"]["rain"],.5)
