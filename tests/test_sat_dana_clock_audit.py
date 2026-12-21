import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from sat_dana_clock_audit import audit

class ClockAudit(unittest.TestCase):
    def test_early_without_civil_bin_change(self):
        r=audit({"a":[[9,609,[[1,8.5,39.11,1.52],[2,599,39.11,1.52]]]]},0,600)
        self.assertEqual(r["outside_nominal"],1)
        self.assertEqual(r["outside_changes_utc_10min"],0)
        self.assertEqual(r["bins"][0]["10"],2)
        self.assertFalse(r["clock_shift_applied"])

    def test_cross_boundary_and_duplicates_detected(self):
        r=audit({"a":[[609,1209,[[1,599,39.11,1.52],[1,610,39.11,1.52]]]]},0,1200)
        self.assertEqual(r["outside_changes_utc_10min"],1)
        self.assertEqual(r["duplicate_ids"],1)

    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            audit({"a":[[9,610,[]]]},0,600)
