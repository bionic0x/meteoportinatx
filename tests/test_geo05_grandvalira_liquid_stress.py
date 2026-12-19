import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_liquid_stress import trajectory, run, CAPS
from geo05_grandvalira_liquid_retention import LF, CI


class LiquidStressTests(unittest.TestCase):
    def test_isothermal_closed_form(self):
        for cap in CAPS:
            r=trajectory("isothermal_melt",cap,300)
            ml=100*10800/LF
            self.assertAlmostEqual(r["melt"],ml)
            self.assertAlmostEqual(r["drain"],max(0,(ml-cap*25)/(1-cap)))
            self.assertAlmostEqual(r["final_liquid_kg_m2"],ml-r["drain"])

    def test_cold_content_and_refreeze(self):
        a,b,c=(trajectory("warm_then_cool",cap,300) for cap in CAPS)
        self.assertAlmostEqual(a["melt"],(100*10800-25*5*CI)/LF)
        self.assertGreater(a["drain"],b["drain"])
        self.assertGreater(b["drain"],c["drain"])
        self.assertAlmostEqual(c["drain"],0.)
        self.assertAlmostEqual(c["refreeze"],c["melt"])
        self.assertGreater(c["final_temperature_c"],a["final_temperature_c"])

    def test_rain_on_snow(self):
        a,b,c=(trajectory("rain_on_cold",cap,300) for cap in CAPS)
        self.assertAlmostEqual(a["rain"],3.)
        self.assertGreater(a["refreeze"],0.)
        self.assertGreater(a["drain"],b["drain"])
        self.assertAlmostEqual(c["drain"],0.)
        self.assertGreater(c["final_liquid_kg_m2"],0.)
        self.assertAlmostEqual(c["final_swe_kg_m2"],28.)

    def test_all_trajectories_and_residuals(self):
        d=run()
        self.assertEqual(len(d["scenarios"]),12)
        self.assertFalse(d["operational"])
        self.assertIsNone(d["actual_melt"])
        q=d["checks"]
        self.assertLess(q["max_mass_residual_kg_m2"],1e-9)
        self.assertLess(q["max_energy_residual_j_m2"],1e-5)
        self.assertLess(q["max_capacity_excess"],1e-10)
        self.assertLess(q["max_analytic_drain_error_kg_m2"],1e-9)
        self.assertLess(q["max_step_temperature_difference_c"],1e-8)
        self.assertLess(q["max_step_drain_difference_kg_m2"],1e-8)
