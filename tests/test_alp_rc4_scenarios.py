import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_pack import step,simulate
from alp_plan import plan


class TestPack(unittest.TestCase):
    def test_mass_conservation(self):
        n,a,m=step(10,20,2,3,12,4)
        self.assertAlmostEqual(n+a+m,35)
        self.assertAlmostEqual(m,2)

    def test_capped_melt(self):
        self.assertEqual(step(1,1,0,0,60,5),(0,0,2))

    def test_unknown(self):
        self.assertIsNone(step(None,0,0,0,-2,3.5))

    def test_scenario_missing_persists(self):
        r=simulate({"schema":"alp-pack-input/1","basis":"hypothesis",
                    "initial":{"natural_swe_mm":10,"technical_swe_mm":0},
                    "times_utc":["2026-12-17T00:00Z","2026-12-17T01:00Z","2026-12-17T02:00Z"],
                    "natural_swe_input_mm":[0,None,1],"technical_swe_input_mm":[0,0,0],"temperature_c":[-2,-2,-2]})
        rows=r["scenarios"]["central"]["rows"]
        self.assertEqual(rows[0]["total_swe_mm"],10)
        self.assertIsNone(rows[0]["depth_cm"])
        self.assertIsNone(rows[2]["total_swe_mm"])


class TestPlan(unittest.TestCase):
    def visit(self,domain,day):
        return {"domain":domain,"date":day,"ticket_eur":57,"pass_eligible":True,"pass_surcharge_eur":0,
                "roundtrip_km":60,"litres_per_100km":6,"fuel_eur_l":1.5,"tolls_eur":0,"parking_eur":0}

    def snapshot(self,km):
        return {"records":[{"domain":"masella","state":"parsed","retrieved_at":"2026-12-17T09:00Z",
                           "report":{"report_date":"2026-12-17","km_open_declared":km},"raw_sha256":"a"*64}]}

    def test_same_day_only(self):
        s={"pass_cost_eur":100,"visits":[self.visit("masella","2026-12-17"),self.visit("la-molina","2026-12-18")]}
        r=plan(s,[self.snapshot(12)])
        self.assertEqual(r["result"]["known_available_km_days"],12)
        self.assertEqual(r["result"]["missing_availability_days"],1)
        self.assertIsNone(r["result"]["daily_eur_per_available_km_day"])

    def test_conflict(self):
        s={"pass_cost_eur":100,"visits":[self.visit("masella","2026-12-17")]}
        r=plan(s,[self.snapshot(12),self.snapshot(15)])
        self.assertEqual(r["evidence"][0]["state"],"CONFLICTING_DECLARATIONS")
        self.assertIsNone(r["evidence"][0]["available_km_declared"])

    def test_no_fabricated_full_domain(self):
        s={"pass_cost_eur":100,"visits":[self.visit("alp2500","2026-12-17")]}
        r=plan(s,[self.snapshot(12)])
        self.assertIsNone(r["evidence"][0]["available_km_declared"])
