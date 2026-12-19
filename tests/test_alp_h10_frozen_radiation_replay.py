import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_frozen_radiation_replay import CYCLE,CELL,SCENARIOS,stamp,pair_gfs,scenario

class FrozenReplay(unittest.TestCase):
    def rows(self):
        return [dict(cycle_utc=CYCLE,native_lat=CELL[0],native_lon=CELL[1],field=f,
                     interval_start_utc=stamp(i-1),interval_end_utc=stamp(i),
                     mean_w_m2=100. if f=="DSWRF" else 300.,source_sha256="a"*64)
                for i in range(7,12) for f in ("DSWRF","DLWRF")]
    def test_scenario_closure(self):
        pairs=pair_gfs(self.rows(),{"a"*64})
        r=scenario("GFS025",pairs,SCENARIOS[0])["result"]
        self.assertEqual(len(r["intervals"]),5)
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0)
        self.assertFalse(r["operational"])
        self.assertTrue(all(abs(x["energy"]["energy_residual_j_m2"])<1e-5 for x in r["intervals"]))
    def test_missing_pair(self):
        with self.assertRaises(ValueError):
            pair_gfs(self.rows()[:-1],{"a"*64})
    def test_unverified_source(self):
        with self.assertRaises(ValueError):
            pair_gfs(self.rows(),set())
    def test_duplicate(self):
        r=self.rows()
        with self.assertRaises(ValueError):
            pair_gfs(r+[r[0]],{"a"*64})
    def test_wrong_cell(self):
        r=self.rows()
        r[0]["native_lat"]=42.75
        with self.assertRaises(ValueError):
            pair_gfs(r,{"a"*64})
