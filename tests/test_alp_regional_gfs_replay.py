from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_regional_gfs_replay import BANDS, counts, checked


class ThreeModelReplay(unittest.TestCase):
    def test_missing_is_unknown_and_gfs_only(self):
        start = datetime(2026,12,18,tzinfo=timezone.utc)
        times = [start+timedelta(hours=i) for i in range(4)]
        values = [[[None]*len(BANDS) for _ in times],
                  [[None]*len(BANDS) for _ in times],
                  [[-4]*len(BANDS) for _ in times]]
        h,w,d=counts(times,values)
        self.assertEqual(h["001"],4*len(BANDS))
        self.assertEqual(w["-4"]["??C"],len(BANDS))
        self.assertEqual(d,[[],[]])

    def test_common_axis_does_not_bridge_holes(self):
        start=datetime(2026,12,18,tzinfo=timezone.utc)
        times=[start,start+timedelta(hours=2)]
        values=[[[0]*len(BANDS) for _ in times] for _ in range(3)]
        with self.assertRaises(ValueError):
            counts(times,values)

    def test_input_hash_gate(self):
        with self.assertRaises(ValueError):
            checked(b"abc","0"*64,3)
