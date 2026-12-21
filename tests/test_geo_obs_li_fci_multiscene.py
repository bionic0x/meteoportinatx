import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ('numpy', 'scipy'))
if HAS_LIBS:
    import numpy as np
    import li_fci_multiscene_shadow as v


@unittest.skipUnless(HAS_LIBS, 'scientific dependencies required in dedicated CI')
class Multiscene(unittest.TestCase):
    def scenes(self, n=3):
        result = []
        for i in range(n):
            bt = np.full((60, 60), 280.)
            bt[20:28, 20+i:28+i] = 230. - i
            result.append(dict(time_utc=f'2026-12-21T12:{i*10:02d}:00Z',
                               grid_id='fixture', x_m=np.arange(60)*2000.,
                               y_m=-np.arange(60)*2000., ir105_bt_k=bt,
                               bt_valid=np.ones((60, 60), bool)))
        return result

    def test_three_and_six_scenes(self):
        for n in (3, 6):
            r = v.track_sequence(self.scenes(n))
            self.assertEqual(len(r['tracklets']), 1)
            p = r['tracklets'][0]
            self.assertEqual(len(p['nodes']), n)
            self.assertAlmostEqual(p['projected_path_speed_m_s'], 2000/600)
            self.assertAlmostEqual(p['ir_bt_cooling_k_per_10min'], 1.)
            self.assertFalse(r['operational'])

    def test_gap_and_grid_refused(self):
        s = self.scenes()
        s[-1]['time_utc'] = '2026-12-21T12:30:00Z'
        with self.assertRaises(ValueError):
            v.track_sequence(s)
        s = self.scenes()
        s[-1]['grid_id'] = 'other'
        with self.assertRaises(ValueError):
            v.track_sequence(s)
        with self.assertRaises(ValueError):
            v.track_sequence(s[:2])

    def test_sequence_support(self):
        s = self.scenes()
        s[0]['bt_valid'][:2, :] = False
        s[2]['bt_valid'][-2:, :] = False
        self.assertEqual(v.track_sequence(s)['state'], 'UNKNOWN_COMMON_SUPPORT')
        s = self.scenes()
        s[0]['bt_valid'][1, 1] = False
        s[2]['bt_valid'][2, 2] = False
        r = v.track_sequence(s)
        self.assertAlmostEqual(r['common_valid_fraction'], 3598/3600)
        self.assertEqual(len(r['tracklets']), 1)

    def test_no_bridge_after_missing_object(self):
        s = self.scenes(4)
        s[1]['ir105_bt_k'][:] = 280.
        self.assertEqual(v.track_sequence(s)['state'], 'UNKNOWN_NO_THREE_SCENE_TRACKLET')

    def test_conflict_and_split(self):
        def row(i, j, state=v.UNIQUE):
            return dict(first_object_id=i, second_object_id=j, state=state)
        for other in (row(1, 9), row(1, None, 'UNKNOWN_SPLIT')):
            a, rejected = v.links(dict(direct_tracks=[row(1, 2)], advected_tracks=[other]))
            self.assertEqual(a, {})
            self.assertIn(1, rejected)
        a, rejected = v.links(dict(direct_tracks=[row(1, 2)], advected_tracks=[row(3, 2)]))
        self.assertEqual(a, {})
        self.assertEqual(set(rejected), {1, 3})


if __name__ == '__main__':
    unittest.main()
