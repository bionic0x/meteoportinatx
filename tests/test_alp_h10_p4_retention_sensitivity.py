import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_p4_retention_sensitivity import build, summarize


class RetentionSensitivity(unittest.TestCase):
    def forcing(self):
        rad=[(0.,250.)]*24
        atm={h:(-3.,-4.,800.,3.,4.) for h in range(0,73,3)}
        intervals=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.25,"non_snow_mm":.05} for i in range(24)]
        choices={str(i):{"intervals":intervals} for i in range(9)}
        return rad,atm,choices

    def test_matched_matrix(self):
        r,a,c=self.forcing()
        out=build(r,a,c,caps=(.02,.05),dts=(300,))
        self.assertEqual(out["complete_trials"],36)
        self.assertEqual(out["complete_controls"],2)
        self.assertEqual(len(out["contrasts_vs_cap_0_02"]),36)
        for x in out["trials"]:
            self.assertAlmostEqual(x["natural_mass_mm"],6.)
            self.assertAlmostEqual(x["rain_mm"]+x["omitted_non_snow_mm"],1.2)
            self.assertLessEqual(x["mass_residual_kg_m2"],1e-7)
            self.assertLessEqual(x["energy_residual_j_m2"],1e-4)
        for x in out["contrasts_vs_cap_0_02"]:
            if x["cap"]==.02:
                self.assertEqual(x["final_swe_mm"],0.)
                self.assertEqual(x["drain_mm"],0.)

    def test_duplicate_axis_rejected(self):
        r,a,c=self.forcing()
        with self.assertRaises(ValueError):
            build(r,a,c,caps=(.02,.02),dts=(300,))

    def test_incomplete_trial_rejected(self):
        with self.assertRaises(ArithmeticError):
            summarize({"complete":False,"termination":"MISSING_ADJACENT_ENDPOINT"},[],"omit_non_snow")

    def test_missing_native_endpoint_rejected(self):
        r,a,c=self.forcing()
        del a[3]
        with self.assertRaises(ValueError):
            build(r,a,c,caps=(.02,),dts=(300,))
