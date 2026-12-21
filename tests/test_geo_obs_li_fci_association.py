import importlib.util
import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_fci_association as a


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class Association(unittest.TestCase):
    def setUp(self):
        self.end=datetime(2026,12,21,14,tzinfo=timezone.utc)
        self.centres={'portinatx':(1.5,39.1)}

    def test_missing_is_null(self):
        r=a.diagnose([],self.end,self.centres)
        self.assertIsNone(r['lightning_jump'])
        self.assertTrue(all(x is None for x in r['regions']['portinatx']['8']['radius_km']['20']['raw_received_centres']))

    def test_complete_native_zero_is_not_physical_zero(self):
        end=self.end
        p=dict(product='p',sha256='a'*64,start=(end-timedelta(minutes=10)).isoformat(),
               end=end.isoformat(),quality_clear=True)
        data={k:np.array([],dtype='uint32' if k=='flash_id' else float) for k in ('flash_id','flash_time','latitude','longitude')}
        r=a.diagnose([(p,data)],end,self.centres)
        self.assertEqual(r['regions']['portinatx']['8']['radius_km']['20']['raw_received_centres'][-5:],[0]*5)
        self.assertFalse(r['local_exposure_verified'])
        self.assertIsNone(r['physical_flash_density'])

    def test_record_acceleration_abstention(self):
        self.assertIsNone(a.acceleration([0]*8,['NATIVE_SUPPORT_FULL']*8))
        self.assertIsNone(a.acceleration(list(range(8)),['NATIVE_SUPPORT_UNKNOWN']*8))

    def test_acceleration_not_physical_jump(self):
        r=a.acceleration([1,2,4,4,6,9,10,20],['NATIVE_SUPPORT_FULL']*8)
        self.assertGreater(r['standardized_change'],0)
        self.assertIsNone(r['physical_lightning_jump'])

    def test_parallax_scenarios_distinct(self):
        self.assertNotEqual(a.correct(1.5,39.1,8),a.correct(1.5,39.1,16))

    def test_conflicting_product_rejected(self):
        end=self.end
        p=dict(product='p',sha256='a'*64,start=(end-timedelta(minutes=10)).isoformat(),
               end=end.isoformat(),quality_clear=True)
        data={k:np.array([],dtype='uint32' if k=='flash_id' else float) for k in ('flash_id','flash_time','latitude','longitude')}
        with self.assertRaises(ValueError):
            a.diagnose([(p,data),(dict(p,sha256='b'*64),data)],end,self.centres)


if __name__=='__main__':
    unittest.main()
