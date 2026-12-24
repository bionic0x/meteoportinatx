import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

if not all(find_spec(m) for m in ("scipy", "numpy")):
    raise unittest.SkipTest("requires numpy and scipy")

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sat_cells import analyze, assign, candidates


class Cells(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((81, 81))
        self.lon = 1.52 + (x-40)*.022
        self.lat = 39.22 - (y-40)*.022
        self.a = 265. - sum(50*np.exp(-((x-i)**2+(y-40)**2)/24) for i in [31, 49])
        self.prev = (self.a, self.lon, self.lat, 0)

    def test_competing_cores(self):
        self.assertEqual(assign([(1.5,39.1),(1.54,39.1)],(39.1,1.52)),'ambiguous')
        self.assertEqual(assign([], (39.1,1.52)), 'outside')
        self.assertEqual(assign([(1.5,39.1)],(39.1,1.52)), 0)

    def test_multiple(self):
        self.assertEqual(len(candidates(self.a,self.lon,self.lat)),2)
        b=np.roll(self.a,1,axis=1)-2
        r=analyze(self.prev,b,self.lon,self.lat,600,[(300,39.11,1.34),(400,39.11,1.73)])
        self.assertEqual([x['count'] for x in r['cells']], [1,1])
        for x in r['cells']:
            self.assertAlmostEqual(x['motion']['cooling_k_10min'],-2)

    def test_gaps(self):
        for end in (60,1200):
            with self.assertRaises(ValueError):
                analyze(self.prev,self.a,self.lon,self.lat,end,[])
        with self.assertRaises(ValueError):
            analyze(self.prev,self.a,self.lon,self.lat,600,[(600,39,1)])
        with self.assertRaises(ValueError):
            analyze(self.prev,self.a,self.lon+.1,self.lat,600,[])

    def test_missing_motion(self):
        prev=(np.full_like(self.a,np.nan),self.lon,self.lat,0)
        r=analyze(prev,self.a,self.lon,self.lat,600,[(300,39.11,1.32)])
        self.assertEqual(r['stats']['untracked'],1)
        self.assertEqual(r['stats']['matched'],0)
