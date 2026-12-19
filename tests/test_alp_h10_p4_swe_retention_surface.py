import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_p4_swe_retention_surface import build, summarize_cells, axis, matched_contrast


class SweRetention(unittest.TestCase):
    def test_matched_matrix(self):
        rad=[(0.,250.)]*24
        atm={h:(-3.,-4.,800.,3.,4.) for h in range(0,73,3)}
        intervals=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.25,"non_snow_mm":.05} for i in range(24)]
        c={str(i):{"intervals":intervals} for i in range(9)}
        r=build(rad,atm,c,masses=(100.,),caps=(.02,.05),dts=(300,))
        self.assertEqual(r["expected_trials"],36)
        self.assertEqual(r["complete_trials"],36)
        self.assertEqual(r["complete_controls"],2)
        self.assertEqual(len(r["cells"]),4)
        self.assertTrue(all(x["matched_complete"]==9 for x in r["cells"]))
        self.assertTrue(all(abs(x["matched_mass_residual_mm"])<=2e-7 for x in r["trials"]))

    def test_matched_drain_is_not_gross_drain(self):
        control={"complete":True,"final_swe_mm":23.,"drain_mm":2.,"vapor_mm":0.,
                 "melt_mm":3.,"refreeze_mm":1.}
        forced={**control,"final_swe_mm":30.,"drain_mm":3.,"natural_mass_mm":7.,"rain_mm":1.}
        result=matched_contrast(forced,control)
        self.assertEqual(result["delta_drain_mm_vs_control"],1.)
        self.assertEqual(result["matched_mass_residual_mm"],0.)
        self.assertIsNone(matched_contrast(forced,{"complete":False})["delta_drain_mm_vs_control"])
        with self.assertRaises(ArithmeticError):
            matched_contrast({**forced,"final_swe_mm":31.},control)

    def test_unknown_not_zero(self):
        rows=[{"initial_swe_mm":25.,"cap":.02,"mode":"m","complete":False,"drain_mm":None}]
        c,t=summarize_cells(rows,[25.],[.02],["m"],1)
        self.assertIsNone(c[0]["all_no_drain"])
        self.assertIsNone(t[0]["lowest_tested_no_drain_cap"])
        self.assertFalse(t[0]["all_tested_caps_known"])

    def test_nonmonotonic_kept(self):
        rows=[{"initial_swe_mm":25.,"cap":cap,"mode":"m","complete":True,"drain_mm":d}
              for cap,d in ((.01,2.),(.02,0.),(.03,.1))]
        c,t=summarize_cells(rows,[25.],[.01,.02,.03],["m"],1)
        self.assertEqual(t[0]["lowest_tested_no_drain_cap"],.02)
        self.assertTrue(t[0]["higher_tested_cap_with_drain"])
        self.assertEqual(c[0]["drain_range_mm"],[2.,2.])

    def test_duplicate_axis_rejected(self):
        with self.assertRaises(ValueError):
            axis((.02,.02),(.02,.05))
