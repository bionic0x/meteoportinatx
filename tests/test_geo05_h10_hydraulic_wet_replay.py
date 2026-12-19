import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_h10_hydraulic_wet_replay import simulate,replay


class CoupledReplayTests(unittest.TestCase):
    def test_reservoir_schedule(self):
        d=simulate(.7,.15,.05,120)
        self.assertEqual([x["withdrawal_m3"] for x in d["history"]],[12.,12.,7.,0.,0.,0.])
        self.assertEqual([x["storage_m3"] for x in d["history"]],[20.,10.,5.,7.,9.,11.])
        self.assertEqual(d["resources"]["withdrawal_m3"],31.)
        self.assertEqual(d["final_reservoir_m3"],11.)

    def test_conversion_and_phase_oracle(self):
        d=simulate(.7,.15,.05,120)
        p=d["deposition"]
        self.assertAlmostEqual(p["deposited_kg"],21700.)
        self.assertAlmostEqual(p["total_loss_kg"],9300.)
        self.assertAlmostEqual(p["deposited_liquid_kg"],3255.)
        self.assertAlmostEqual(d["snow_ledger"]["produced_mass"],21700.)
        self.assertAlmostEqual(d["snow_ledger"]["produced_enthalpy"],3255*334000.,delta=1e-5)
        self.assertAlmostEqual(d["snow_ledger"]["natural_mass"],4500.)
        self.assertAlmostEqual(d["snow_ledger"]["rain"],4500.)
        self.assertAlmostEqual(d["snow_ledger"]["vapor"],0.)

    def test_zero_retention_no_deposition(self):
        d=simulate(0.,0.,.05,120)
        self.assertEqual(d["deposition"]["deposited_kg"],0.)
        self.assertEqual(d["deposition"]["total_loss_kg"],31000.)
        self.assertEqual(d["snow_ledger"]["produced_mass"],0.)

    def test_all_closures(self):
        d=replay()
        self.assertEqual(len(d["scenarios"]),18)
        self.assertFalse(d["operational"])
        self.assertIsNone(d["actual_production"])
        for k,v in d["max_residuals"].items():
            self.assertLess(v,1e-2 if k.endswith("_j") else 1e-6)

    def test_invalid_parameters(self):
        for args in ((1.1,.15,.05,120),(.7,1.,.05,120),(.7,.15,1.,120),(.7,.15,.05,100)):
            with self.assertRaises(ValueError):
                simulate(*args)
