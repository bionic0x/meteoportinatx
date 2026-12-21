import importlib.util
import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
HAS=importlib.util.find_spec("pyproj") is not None
if HAS:
    import ctth_hypotheses as c

@unittest.skipUnless(HAS,"pyproj in dedicated CI")
class Test(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,10,19,tzinfo=timezone.utc)
        self.h=dict(apparent=[1.52,39.11],ctth_height_geometry=[1.51,39.01],
                    product_delta=[1.51,38.63],state="HOLD",selected_correction=None)
    def test_three_positions_kept(self):
        r=c.associate(self.h,[(1,self.t.timestamp(),39.11,1.52)],self.t,self.t+timedelta(minutes=10),True)
        self.assertEqual(r["raw_received_centres"]["apparent"]["10"],1)
        self.assertEqual(r["raw_received_centres"]["product_delta"]["10"],0)
        self.assertIsNone(r["selected_correction"])
        self.assertIsNone(r["lightning_jump"])
    def test_duplicate_and_half_open(self):
        e=(1,self.t.timestamp(),39.11,1.52)
        r=c.associate(self.h,[e,e,(2,self.t.timestamp()+600,39.11,1.52)],self.t,self.t+timedelta(minutes=10),False)
        self.assertEqual(r["distinct_archived_record_keys"],1)
        self.assertFalse(r["transport_complete"])
    def test_conflict(self):
        with self.assertRaises(ValueError):
            c.associate(self.h,[(1,self.t.timestamp(),39.11,1.52),(1,self.t.timestamp(),39.12,1.52)],self.t,self.t+timedelta(minutes=10),True)
    def test_scalar(self):
        self.assertEqual(c.scalar("[35786400.]"),35786400)
        with self.assertRaises(ValueError):
            c.scalar("[1 2]")
    def test_missing_support_never_promoted(self):
        r=c.associate(self.h,[],self.t,self.t+timedelta(minutes=10),False)
        self.assertFalse(r["local_exposure_verified"])
        self.assertFalse(r["ledger_eligible"])
        self.assertIsNone(r["physical_flash_density"])

if __name__=="__main__":
    unittest.main()
