import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from sat_dana_sst_provenance import clocks

class SSTProvenance(unittest.TestCase):
    def test_disjoint_metadata_not_silently_repaired(self):
        r=clocks([1445040000+i*86400 for i in range(5)],"seconds since 1981-01-01","Gregorian","20231030T190000Z","20231031T070000Z")
        self.assertTrue(r["global_coverage_disjoint"])
        self.assertFalse(r["date_provenance_verified"])
        self.assertEqual(r["coordinate_times_utc"][0],"2026-10-17T00:00:00+00:00")

    def test_wrong_units_or_date_rejected(self):
        with self.assertRaises(ValueError):
            clocks([1445040000],"seconds since 1970-01-01","Gregorian","20231030T190000Z","20231031T070000Z")
        with self.assertRaises(ValueError):
            clocks([1445040000],"seconds since 1981-01-01","Gregorian","20231030T190000Z","20231031T070000Z")
