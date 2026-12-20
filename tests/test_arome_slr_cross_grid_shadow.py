import sys
import unittest
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_slr_cross_grid_shadow as s
from arome_native_thermal_slr import LEVELS


class PairedSLR(unittest.TestCase):
    def fixtures(self):
        profile={"sp":83000,"t2m":263.16,"levels":{p:{"t":263.16,"z":(1000-p)*100} for p in LEVELS},"cell":[42.5,2.025]}
        rows=[{"lead":i,"state":"EXPERIMENTAL","slr":20,
               "valid_utc":(s.INIT+timedelta(hours=i)).isoformat(),"profile":profile} for i in range(7)]
        mass={"intervals":[{"state":"VERIFIED","kg_m2":1,"cell":[42.5,2.04],
                            "start_utc":(s.INIT+timedelta(hours=i)).isoformat(),
                            "end_utc":(s.INIT+timedelta(hours=i+1)).isoformat()} for i in range(6)]}
        return mass,rows

    def test_identical_support_and_no_operational_depth(self):
        mass,rows=self.fixtures()
        result=s.compare_point(mass,rows)
        self.assertEqual(result["fixed_total_cm"]["10"],6)
        self.assertEqual(result["adaptive_sensitivity_total_cm"],12)
        self.assertIsNone(result["operational_depth_cm"])
        self.assertFalse(result["terrain_equivalence"])

    def test_gap_never_aggregated(self):
        mass,rows=self.fixtures()
        mass["intervals"][2]["state"]="UNKNOWN"
        result=s.compare_point(mass,rows)
        self.assertEqual(result["valid_hours"],5)
        self.assertIsNone(result["fixed_total_cm"])
        self.assertIsNone(result["adaptive_sensitivity_total_cm"])
