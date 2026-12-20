import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_p4_initial_state import initial_states, build, outcome


class InitialState(unittest.TestCase):
    def test_matched_energy(self):
        states=initial_states()
        self.assertEqual(len(states),9)
        reference=next(x for x in states if x["initialization"]=="shared_reference")
        for x in states:
            if x["initialization"]=="fixed_cold_content":
                self.assertAlmostEqual(x["initial_cold_content_j_m2"],reference["initial_cold_content_j_m2"])
        self.assertEqual(next(x for x in states if x["initial_swe_mm"]==25 and x["initialization"]=="fixed_cold_content")["initial_temp_c"],-20.)

    def test_reference_matrix(self):
        rad=[(0.,250.)]*24
        atm={h:(-3.,-4.,800.,3.,4.) for h in range(0,73,3)}
        intervals=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.25,"non_snow_mm":.05} for i in range(24)]
        c={str(i):{"intervals":intervals} for i in range(9)}
        r=build(rad,atm,c,masses=(100.,),dts=(300,))
        self.assertEqual(r["expected_trials"],18)
        self.assertEqual(r["complete_trials"],18)
        self.assertEqual(r["complete_controls"],1)
        self.assertEqual(r["fixed_cold_minus_fixed_temperature"],[])

    def test_partial_not_72h(self):
        r=outcome({"complete":False,"termination":"BUCKET_DOMAIN_REJECTED","elapsed_seconds":300,
                   "mass_residual_kg_m2":0.,"energy_residual_j_m2":0.},[],"omit_non_snow")
        self.assertIsNone(r["final_swe_mm"])
        self.assertIsNone(r["drain_mm"])
        self.assertFalse(r["complete"])

    def test_duplicate_mass(self):
        with self.assertRaises(ValueError):
            initial_states((100.,100.))
