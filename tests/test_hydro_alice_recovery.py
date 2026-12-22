from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import hydro_alice_recovery as r

class Recovery(unittest.TestCase):
    def test_mask(self):
        m=r.witness_mask()
        v=[-32768 if x else 350 for x in m]
        q=r.classify(v,[False]*224)
        self.assertEqual(q["candidate_cells"],170)
        self.assertEqual(q["sentinel_count"],54)
        self.assertFalse(q["provider_mask_certified"])
    def test_new_missing(self):
        m=r.witness_mask()
        v=[-32768 if x else 350 for x in m]
        v[m.index(0)]=-32768
        with self.assertRaises(ValueError):r.classify(v,[False]*224)
    def test_other_negative(self):
        v=[350]*224
        v[0]=-1
        with self.assertRaises(ValueError):r.classify(v,[False]*224)
    def test_length(self):
        with self.assertRaises(ValueError):r.classify([350],[False])
    def test_tile(self):
        for t in r.TILES:
            q=parse_qs(urlsplit(r.tile_url("1984",t)).query)
            self.assertEqual(q["bbox"],[",".join(map(str,t))])
            self.assertEqual(q["size"],["1375,1625"])
        with self.assertRaises(ValueError):r.tile_url("2024",r.TILES[0])
