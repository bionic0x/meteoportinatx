import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_sector_sensitivity as s
class Contract(unittest.TestCase):
    def test_shared_and_circuit_limits(self):
        c={str(i):{"lon":i} for i in range(28)};g=s.group(c)
        r=s.simulate([{"candidate":i,"gates":[{"threshold_c":-2.,"wind_limit_ms":6.,"states":["SAMPLED_ELIGIBLE"]*6 if i!="0" else ["UNKNOWN"]*6}]} for i in g],g,-2.,6.)
        self.assertEqual(len(g),28)
        self.assertTrue(all(h["unknown"]==1 for h in r["hours"]))
        self.assertLessEqual(r["totals"]["water_m3"],288.00000001)
        self.assertTrue(all(a["id"]!="0" for h in r["hours"] for a in h["dispatch"]["allocations"]))
    def test_reject_unmatched_assignment(self):
        with self.assertRaises(ValueError):s.simulate([],{"x":"west_fixture"},-2.,6.)
