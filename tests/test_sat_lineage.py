import unittest
from importlib.util import find_spec

if not all(find_spec(m) for m in ("scipy","numpy")):
    raise unittest.SkipTest("requires numpy and scipy")

from scripts.sat_lineage import link
from scripts.sat_ctth_match import parse,label


def cell(x=1.5):
    return dict(xy=[x,39],src=[x,39],count=1,motion=dict(cooling_k_10min=-2))


class Lineage(unittest.TestCase):
    a="2026-10-19T04:19:27+02:00"
    b="2026-10-19T04:29:27+02:00"
    c="2026-10-19T04:49:27+02:00"

    def test_persistent_then_gap(self):
        data={t:dict(cells=[cell()]) for t in (self.a,self.b,self.c)}
        rows=link(data,{t:{"0":12} for t in data})
        self.assertEqual([x['age'] for x in rows],[1,2,1])
        self.assertEqual(rows[1]['speed_kmh'],0)
        self.assertIsNone(rows[2]['speed_kmh'])

    def test_no_inheritance_on_split(self):
        data={self.a:dict(cells=[cell()]),self.b:dict(cells=[cell(),cell(1.51)])}
        self.assertEqual(len(set(x['id'] for x in link(data))),3)

    def test_missing_height(self):
        self.assertEqual(label([cell()],{},0.3,39,1.5),'incomplete')
        self.assertEqual(label([cell()],{'0':12},0.3,38.9,1.5),'0')
        with self.assertRaises(ValueError):
            label([cell()],{'0':12},1,39,1.5)

    def test_metadata(self):
        line=f'OBS CTH {self.a} scan [[[11847,211,3,2,1],[9500,227,3,1,6]]]'
        data={self.a:dict(cells=[cell()])}
        self.assertEqual(parse([line],data)[self.a]['0'],11.847)
        with self.assertRaises(ValueError):
            parse([line,line],data)

    def test_ray(self):
        from scripts.sat_ray_check import ray,compare
        self.assertAlmostEqual(ray(1.52,39.11,0)[1],39.11)
        self.assertAlmostEqual(ray(0,0,12)[1],0)
        obs=compare(1.483,39.286,11.847,-.01,-.49)
        self.assertLess(obs["sphere_km"],.02)
        self.assertGreater(obs["native_km"],40)
        self.assertEqual(obs["flag"],"disagreement")
        self.assertFalse(obs["operational"])
        with self.assertRaises(ValueError):
            ray(180,0,12)
