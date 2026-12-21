import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','scipy'))
if HAS_LIBS:
    import numpy as np
    import li_fci_overlap_advection_shadow as v


@unittest.skipUnless(HAS_LIBS,'optional scientific dependencies; required in dedicated CI')
class Overlap(unittest.TestCase):
    def pair(self):
        def s(t):
            return dict(time_utc=t,grid_id='fixture',x_m=np.arange(40)*2000.,
                        y_m=-np.arange(40)*2000.,ir105_bt_k=np.full((40,40),280.),
                        bt_valid=np.ones((40,40),bool))
        return s('2026-12-21T12:50:00Z'),s('2026-12-21T13:00:00Z')

    def test_translation_recovery_and_nonpromotion(self):
        a,b=self.pair()
        rng=np.random.default_rng(42)
        a['ir105_bt_k'][:]=rng.uniform(265,300,(40,40))
        a['ir105_bt_k'][14:19,14:19]=230.
        b['ir105_bt_k'][:]=v.shifted(a['ir105_bt_k'],1,2)
        # Newly exposed scene edges contain synthetic warm background.
        b['ir105_bt_k'][:1,:]=280.
        b['ir105_bt_k'][:,:2]=280.
        b['ir105_bt_k'][15:20,16:21]-=5.
        r=v.track(a,b,max_shift=4)
        self.assertEqual(r['translation']['state'],'SCENE_TRANSLATION_CANDIDATE')
        self.assertEqual((r['translation']['candidate_row_shift'],r['translation']['candidate_column_shift']),(1,2))
        self.assertEqual(r['advected_tracks'][0]['state'],'UNIQUE_OVERLAP_CANDIDATE')
        self.assertEqual(r['advected_tracks'][0]['ir_bt_cooling_k_per_10min'],5.)
        self.assertFalse(r['physical_cell_identity_verified'])
        self.assertFalse(r['operational'])

    def test_direct_overlap(self):
        a,b=self.pair()
        a['ir105_bt_k'][12:18,12:18]=230
        b['ir105_bt_k'][12:18,13:19]=225
        r=v.track(a,b)
        self.assertEqual(r['direct_tracks'][0]['state'],'UNIQUE_OVERLAP_CANDIDATE')
        self.assertAlmostEqual(r['direct_tracks'][0]['iou'],5/7)

    def test_split_and_merge(self):
        a,b=self.pair()
        a['ir105_bt_k'][12:18,12:19]=230.
        b['ir105_bt_k'][12:18,12:15]=225.
        b['ir105_bt_k'][12:18,16:19]=225.
        self.assertEqual(v.track(a,b)['direct_tracks'][0]['state'],'UNKNOWN_SPLIT')
        a['time_utc'],b['time_utc']=b['time_utc'],a['time_utc']
        self.assertTrue(all(x['state']=='UNKNOWN_MERGE' for x in v.track(b,a)['direct_tracks']))

    def test_edge(self):
        a,b=self.pair()
        a['ir105_bt_k'][:4,:4]=230
        b['ir105_bt_k'][:4,:4]=225
        self.assertEqual(v.track(a,b)['direct_tracks'][0]['state'],'UNKNOWN_EDGE_OR_MISSING_SUPPORT')

    def test_constant_scene_unknown(self):
        a,b=self.pair()
        r=v.track(a,b)
        self.assertEqual(r['translation']['state'],'UNKNOWN_TRANSLATION')
        self.assertEqual(r['direct_tracks'],[])

    def test_common_support_and_bad_shift(self):
        a,b=self.pair()
        b['bt_valid'][:8,:]=False
        self.assertEqual(v.track(a,b)['state'],'UNKNOWN_COMMON_SUPPORT')
        with self.assertRaises(ValueError):v.track(a,b,max_shift=9)

    def test_small_grid_no_broadcast_error(self):
        a=np.full((3,4),280.)
        r=v.translation(a,a,np.ones_like(a,bool),np.ones_like(a,bool),8)
        self.assertEqual(r['state'],'UNKNOWN_TRANSLATION')


if __name__=='__main__':unittest.main()
