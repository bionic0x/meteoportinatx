import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_shared_resource_shadow as shared
import arome_wcs_north_west_shadow as west

class Contract(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(len(west.ROSTER),30)
        self.assertEqual(len(west.POINTS),6)
        self.assertEqual(len(west.MISSING),3)
    def test_shared_budget(self):
        rows=[{"candidate":str(i),"gates":[{"threshold_c":-2.,"wind_limit_ms":6.,"states":["SAMPLED_ELIGIBLE"]*6 if i else ["UNKNOWN"]*6}]} for i in range(28)]
        r=shared.simulate(rows,-2.,6.,shared.CAPACITY["low"])
        self.assertEqual(r["unknown_slots"],6)
        self.assertLessEqual(r["totals"]["withdrawal_m3"],72)
        self.assertTrue(all(x["dispatch"]["withdrawal_m3"]<=12.00000001 for x in r["hours"]))
        self.assertTrue(all(a["id"]!="0" for h in r["hours"] for a in h["dispatch"]["allocations"]))
