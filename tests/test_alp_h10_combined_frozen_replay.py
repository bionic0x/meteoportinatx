import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_h10_combined_frozen_replay as m
from geo05_h10_native_wetbulb_gate import replay


class CombinedReplay(unittest.TestCase):
    def fixture(self):
        a=(-5.,-5.,800.,0.,0.)
        atm={h:a for h in range(0,73,3)}
        rad=[(0.,250.)]*24
        intervals=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.25,"non_snow_mm":.05} for i in range(24)]
        choices={str(i):{"intervals":intervals} for i in range(9)}
        return rad,atm,choices,{tw:replay(atm,tw,6.) for tw in (-2.,-4.)}

    def test_complete_matched_matrix(self):
        rad,atm,choices,dispatches=self.fixture()
        x=m.build(rad,atm,choices,dispatches)
        self.assertEqual(x["complete_trials"],90)
        self.assertFalse(x["operational"])
        self.assertIsNone(x["remaining_mass_by_origin"])
        for row in x["trials"]:
            self.assertLessEqual(abs(row["contrast_residual_mm"]),1e-7)
            if row["case"]=="off":
                self.assertEqual(row["produced_mass_mm"],0.)
                self.assertEqual(row["delta_swe_vs_off_mm"],0.)
            else:
                self.assertGreater(row["produced_mass_mm"],0.)
                self.assertGreaterEqual(row["produced_enthalpy_j_m2"],0.)

    def test_reject_incomplete_forcing_and_receipt(self):
        rad,atm,choices,dispatches=self.fixture()
        with self.assertRaises(ValueError):
            m.build(rad[:-1],atm,choices,dispatches)
        with self.assertRaises(ValueError):
            m.verified_dispatches(atm,{})

    def test_reject_mutated_archived_dispatch(self):
        _,atm,_,dispatches=self.fixture()
        gate={"schema":"geo05-h10-native-wetbulb-gate/1","cycle_utc":m.CYCLE,
              "native_cell":m.CELL,"archive_sha256":m.ATMOSPHERE_SHA,
              "fresh_decoded_fields":125,"operational":False,"calibrated":False,
              "actual_production":None,"scenarios":{f"tw={tw:g};wind=6":copy.deepcopy(x)
                                                      for tw,x in dispatches.items()}}
        gate["scenarios"]["tw=-2;wind=6"]["totals"]["deposited_kg"]+=1
        with self.assertRaises(ArithmeticError):
            m.verified_dispatches(atm,gate)
