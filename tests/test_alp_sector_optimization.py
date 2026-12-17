import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_sector_optimization import Sector,Action,optimize

class TestOptimization(unittest.TestCase):
    def run_case(self, **kw):
        off=Action(0,0,0)
        on=Action(1,1,1000)
        args=dict(sectors=[Sector("base",10,0,1000,()),Sector("upper",100,0,1000,("base",))],
                  options=[{"base":[off,on],"upper":[off,on]}]*2,
                  losses=[[{"base":0,"upper":0}]*2],refill=[0,0],
                  water_initial=2,water_capacity=2,reserve=0,
                  hourly_water_cap=[1,1],hourly_energy_cap=[1,1],price=[1,2])
        args.update(kw)
        return optimize(**args)
    def test_connected(self):
        r=self.run_case()
        self.assertEqual(r["status"],"EXACT_DISCRETE_OPTIMUM")
        self.assertEqual(r["solution"]["worst_connected_m2"],110)
        self.assertEqual(r["solution"]["water_m3"],2)
    def test_no_access(self):
        r=self.run_case(water_initial=1)
        self.assertEqual(r["solution"]["worst_connected_m2"],10)
    def test_reserve(self):
        self.assertEqual(self.run_case(reserve=2)["solution"]["water_m3"],0)
    def test_power(self):
        self.assertEqual(self.run_case(hourly_energy_cap=[0,0])["solution"]["water_m3"],0)
    def test_cost(self):
        r=self.run_case(water_initial=1)
        self.assertEqual(r["solution"]["cost_eur"],1)
    def test_robust(self):
        r=self.run_case(losses=[[{"base":0,"upper":0}]*2,[{"base":0,"upper":1000}]*2])
        self.assertEqual(r["solution"]["worst_connected_m2"],10)
    def test_search_limit(self):
        self.assertEqual(self.run_case(max_nodes=1)["status"],"SEARCH_LIMIT")
    def test_cycle(self):
        with self.assertRaises(ValueError):
            self.run_case(sectors=[Sector("base",10,0,1000,("upper",)),Sector("upper",100,0,1000,("base",))])
