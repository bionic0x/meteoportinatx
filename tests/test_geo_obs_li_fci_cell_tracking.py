import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','scipy'))
if HAS_LIBS:
    import numpy as np
    import li_fci_cell_tracking_shadow as v


@unittest.skipUnless(HAS_LIBS,'optional scientific dependencies; required in dedicated CI')
class Tracking(unittest.TestCase):
    def pair(self):
        def s(t):
            return dict(time_utc=t,grid_id='synthetic-grid',x_m=np.arange(30)*2000.,
                        y_m=-np.arange(30)*2000.,ir105_bt_k=np.full((30,30),280.),
                        bt_valid=np.ones((30,30),dtype=bool))
        a=s('2026-12-21T12:50:00Z');b=s('2026-12-21T13:00:00Z')
        a['ir105_bt_k'][10:13,10:13]=230.
        b['ir105_bt_k'][11:14,12:15]=225.
        return a,b

    def test_motion_and_bt_cooling(self):
        a,b=self.pair()
        r=v.track(a,b,max_projected_speed_m_s=20)
        t=r['tracks'][0]
        self.assertEqual(t['state'],'UNIQUE_KINEMATIC_CANDIDATE')
        self.assertEqual(t['delta_x_m'],4000)
        self.assertEqual(t['delta_y_m'],-2000)
        self.assertAlmostEqual(t['projected_speed_m_s'],(4000**2+2000**2)**.5/600)
        self.assertEqual(t['ir_bt_cooling_k_per_10min'],5.)
        self.assertIsNone(t['ctt_cooling_k_per_10min'])
        self.assertFalse(r['physical_cell_identity_verified'])
        self.assertFalse(r['operational'])

    def test_separate_ctth_and_missing_retrieval(self):
        a,b=self.pair()
        for s,h,c in [(a,8000.,228.),(b,10000.,224.)]:
            s['ctth']=dict(height_m=np.full((30,30),h),temperature_k=np.full((30,30),c),
                           valid=np.ones((30,30),dtype=bool))
        t=v.track(a,b,max_projected_speed_m_s=20)['tracks'][0]
        self.assertEqual(t['cth_change_m_per_10min'],2000.)
        self.assertEqual(t['ctt_cooling_k_per_10min'],4.)
        b['ctth']['valid'][12,13]=False
        t=v.track(a,b,max_projected_speed_m_s=20)['tracks'][0]
        self.assertIsNone(t['cth_change_m_per_10min'])
        self.assertEqual(t['ir_bt_cooling_k_per_10min'],5.)

    def test_split_is_unknown(self):
        a,b=self.pair()
        b['ir105_bt_k'][7:9,10:12]=225.
        t=v.track(a,b,max_projected_speed_m_s=20)['tracks'][0]
        self.assertEqual(t['state'],'UNKNOWN_ASSOCIATION')
        self.assertIsNone(t['ir_bt_cooling_k_per_10min'])

    def test_missing_common_support(self):
        a,b=self.pair()
        b['bt_valid'][:10,:]=False
        self.assertEqual(v.track(a,b)['state'],'UNKNOWN_COMMON_SUPPORT')

    def test_censored_edge(self):
        a,b=self.pair()
        b['bt_valid'][11,15]=False
        t=v.track(a,b,max_projected_speed_m_s=20)['tracks'][0]
        self.assertEqual(t['state'],'UNKNOWN_EDGE_OR_MISSING_SUPPORT')
        self.assertIsNone(t['projected_speed_m_s'])

    def test_grid_and_time_rejected(self):
        a,b=self.pair()
        b['grid_id']='other'
        with self.assertRaises(ValueError):v.track(a,b)
        a,b=self.pair()
        b['time_utc']='2026-12-21T13:30:00Z'
        with self.assertRaises(ValueError):v.track(a,b)


if __name__=='__main__':unittest.main()
