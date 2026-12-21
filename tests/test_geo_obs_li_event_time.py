import sys
import unittest
from pathlib import Path
import importlib.util
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ('h5py','numpy','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_v3_event_time as v


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class EventTime(unittest.TestCase):
    def setUp(self):
        self.start=v.utc('2026-12-20T22:00:00Z')
        self.end=v.utc('2026-12-20T22:20:00Z')
        self.t=v.seconds(self.start)

    def product(self,name='a',offset=0,times=(0,119,120,599),quality=True,sha='a'*64,ids=None):
        p=dict(product=name,sha256=sha,quality_clear=quality,
            start=(self.start+v.timedelta(seconds=offset)).isoformat(),
            end=(self.start+v.timedelta(seconds=offset+600)).isoformat())
        n=len(times)
        d=dict(flash_id=np.array(ids if ids is not None else range(n),dtype='u4'),
            flash_time=np.array(times,dtype=float)+self.t,
            latitude=np.full(n,v.seq.SITE[1]),longitude=np.full(n,v.seq.SITE[0]))
        return p,d

    def audit(self,products):
        return v.accumulate(products,self.start,self.end,120)

    def test_half_open_bins_and_unknown_gap(self):
        r=self.audit([self.product()])
        self.assertEqual([x['raw_received_rows'] for x in r['bins']],
                         [2,1,0,0,1,None,None,None,None,None])
        self.assertEqual(r['full_clear_native_bins'],5)
        self.assertFalse(r['local_pixel_coverage_verified'])
        self.assertIsNone(r['physical_flash_density'])

    def test_late_delivery_uses_nominal_time(self):
        r=self.audit([self.product(offset=600,times=(599,600),ids=[9,10])])
        self.assertEqual(r['before_own_cycle_rows'],1)
        self.assertEqual(r['bins'][4]['raw_received_rows'],1)
        self.assertEqual(r['bins'][4]['rows_inside_own_cycle'],0)
        self.assertEqual(r['bins'][4]['state'],'NATIVE_SUPPORT_UNKNOWN')
        self.assertEqual(r['bins'][5]['raw_received_rows'],1)

    def test_identical_product_counted_once(self):
        p=self.product()
        r=self.audit([p,p])
        self.assertEqual(r['unique_native_products'],1)
        self.assertEqual(r['decoded_rows'],4)

    def test_conflicting_product_rejected(self):
        with self.assertRaises(ValueError):
            self.audit([self.product(),self.product(sha='b'*64)])

    def test_repeated_id_not_silently_removed(self):
        r=self.audit([self.product(),self.product(name='b',offset=600,times=(600,),ids=[0])])
        self.assertEqual(r['raw_id_repeat_occurrences'],1)
        self.assertEqual(r['decoded_rows'],5)
        self.assertFalse(r['physical_flash_deduplication_verified'])

    def test_partial_seconds_and_quality(self):
        r=self.audit([self.product(offset=3,quality=False)])
        self.assertEqual(r['bins'][0]['native_support_seconds'],117)
        self.assertEqual(r['bins'][0]['state'],'NATIVE_SUPPORT_PARTIAL')
        self.assertEqual(r['bins'][1]['state'],'NATIVE_SUPPORT_QUALITY_FLAGGED')
        self.assertEqual(r['bins'][5]['native_support_seconds'],3)

    def test_union_no_double_count(self):
        self.assertEqual(v.union_seconds([(0,60),(20,80),(90,120)],0,120),110)

    def test_end_excluded_and_tail_unknown(self):
        r=self.audit([self.product(offset=600,times=(1199,1200))])
        self.assertEqual(r['bins'][-1]['raw_received_rows'],1)
        self.assertEqual(r['after_own_cycle_rows'],1)
        self.assertFalse(r['delivery_tail_complete_verified'])
        self.assertIsNone(r['lightning_jump'])


if __name__=='__main__':unittest.main()
