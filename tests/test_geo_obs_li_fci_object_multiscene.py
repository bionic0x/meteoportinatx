import importlib.util
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','scipy'))
if HAS_LIBS:
    import numpy as np
    import li_fci_object_multiscene as m


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class Objects(unittest.TestCase):
    def fixture(self):
        rng=np.random.default_rng(42)
        a=rng.normal(270,2,(100,100))
        a[30:37,30:37]=rng.uniform(216,232,(7,7))
        a[32,32]=200
        a[65:72,65:72]=rng.uniform(216,232,(7,7))
        a[68,68]=200
        return a,np.ones(a.shape,dtype=bool)

    def test_independent_local_displacements(self):
        a,roi=self.fixture()
        b=a.copy()
        for sl,dy,dx in [((slice(20,47),slice(20,47)),2,-3),((slice(55,82),slice(55,82)),-3,2)]:
            b[sl]=np.roll(a[sl],(dy,dx),axis=(0,1))
        r=m.pair(a,b,roi,600)
        got={(d['dy_px'],d['dx_px']) for d in r['diagnostics'] if d['state']=='LOCAL_PROPOSAL'}
        self.assertEqual(got,{(2,-3),(-3,2)})
        self.assertEqual(sum(e['state']=='UNIQUE_OBJECT_PROPOSAL' for e in r['local_edges']),2)

    def test_direct_split_and_merge(self):
        a=np.full((60,60),270.)
        a[25:32,25:34]=220.
        b=a.copy();b[25:32,29]=270.
        roi=np.ones(a.shape,dtype=bool)
        self.assertEqual(len(m.pair(a,b,roi,600)['direct_splits']),1)
        self.assertEqual(len(m.pair(b,a,roi,600)['direct_merges']),1)

    def test_three_scene_chain(self):
        a,roi=self.fixture()
        frames=[dict(grid_id='fixture',x_m=np.arange(100),y_m=np.arange(100),
                     time_utc=f'2026-12-21T00:{i*10:02d}:00+00:00',
                     ir=np.roll(a,(i,-i),axis=(0,1))) for i in range(3)]
        r=m.sequence(frames,roi)
        self.assertEqual(len(r['chains']),2)
        self.assertTrue(all(len(c)==3 for c in r['chains']))
        self.assertFalse(r['operational'])
        frames[2]['time_utc']='2026-12-21T00:30:00+00:00'
        with self.assertRaises(ValueError):m.sequence(frames,roi)

    def test_censored_unknown(self):
        a,roi=self.fixture()
        a[29,32]=np.nan
        r=m.pair(a,a,roi,600)
        self.assertIn('UNKNOWN_CENSORED',[d['state'] for d in r['diagnostics']])


if __name__=='__main__':unittest.main()
