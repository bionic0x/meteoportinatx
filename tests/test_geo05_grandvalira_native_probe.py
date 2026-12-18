import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_native_probe import CELLS, BANDS, summarize  # noqa: E402


class NativeProbeTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(CELLS),6)
        self.assertEqual(sum(v[2] for v in CELLS.values()),2115)
        self.assertEqual(BANDS[-1],2650)

    def test_missing_surface_anchor(self):
        row={"latitude":42.56,"longitude":1.64,"elevation":1500,
             "utc_offset_seconds":0,"hourly":{"time":["2026-12-18T16:00"]}}
        r=summarize(row,"icon_eu",datetime(2026,12,18,15,tzinfo=timezone.utc),42.56,1.64)
        self.assertEqual(r["known_band_hours_total"],0)
        self.assertEqual(r["expected_band_hours"],21)

    def test_reject_wrong_location(self):
        with self.assertRaises(ValueError):
            summarize({"latitude":0,"longitude":0,"utc_offset_seconds":0},"icon_eu",
                      datetime(2026,12,18,tzinfo=timezone.utc),42.56,1.64)
