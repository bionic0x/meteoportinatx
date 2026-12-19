import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_h10_native_wetbulb_gate import gate_request,gate_sector,sampled_hours,replay
from alp_resource_constraints import Request
from alp_snowmaking_control import Sector

def sample(t=-4.,td=-4.,w=2.):
    return {"air_c":t,"dewpoint_c":td,"pressure_hpa":800.,"wind_ms":w}

class GateTests(unittest.TestCase):
    def setUp(self):
        self.q=Request("A","C",10.,2.,5.,.7,0)

    def test_equal_limit_and_original_request(self):
        q,r=gate_request(self.q,[sample()]*3,-4.,6.)
        self.assertEqual(q,self.q)
        self.assertEqual(r["status"],"SAMPLED_ELIGIBLE")

    def test_warm_and_wind_samples_block(self):
        for s,expected in ((sample(-1.,-1.),"WARM"),(sample(w=7.),"WIND"),
                           (sample(-1.,-1.,7.),"WARM_AND_WIND")):
            q,r=gate_request(self.q,[sample(),s,sample()],-2.,6.)
            self.assertEqual(r["status"],expected)
            self.assertEqual((q.max_flow_m3h,q.min_flow_m3h),(0.,0.))

    def test_unknown_not_zero_weather(self):
        for s in (None,sample(td=0.),sample(w=float("nan"))):
            q,r=gate_request(self.q,[sample(),s,sample()],-2.,6.)
            self.assertEqual(r["status"],"UNKNOWN")
            self.assertIsNone(r["sampled_eligible"])
            self.assertEqual(q.max_flow_m3h,0.)

    def test_missing_endpoint_not_bridged(self):
        a=(-5.,-5.,800.,0.,0.)
        h=sampled_hours({0:a,6:a})
        self.assertEqual(h[0],[None]*3)
        self.assertEqual(h[5],[None]*3)

    def test_sector_adapter_preserves_target(self):
        s=Sector("A",2000.,10.,30.,400.,0.,2.,False,self.q)
        q,r=gate_sector(s,[sample(-1.,-1.)]*3,-2.,6.)
        self.assertEqual(q.target_cm,s.target_cm)
        self.assertEqual(q.machine.max_flow_m3h,0.)

    def test_replay_closes_and_unknown_blocks(self):
        a=(-5.,-5.,800.,0.,0.)
        d=replay({0:a,3:a},-2.,6.)
        self.assertEqual(d["known_hours"],3)
        self.assertEqual(d["sampled_eligible_hours"],3)
        self.assertEqual(d["actual_running_hours_in_fixture"],3)
        self.assertEqual(d["totals"]["withdrawal_m3"],30.)
        self.assertAlmostEqual(d["water_residual_m3"],0.)
        self.assertAlmostEqual(d["conversion_residual_kg"],0.)
