import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_economics import evaluate


class TestAlpEconomics(unittest.TestCase):
    def plan(self):
        return {"pass_cost_eur":90,"visits":[
            {"date":f"2027-01-0{i}","ticket_eur":57,"pass_eligible":True,"pass_surcharge_eur":0,
             "roundtrip_km":100,"litres_per_100km":6,"fuel_eur_l":1.5,"tolls_eur":0,"parking_eur":0,
             "available_km":50,"nominal_km":145,"availability_basis":"hypothesis"} for i in (4,5)]}

    def test_cost(self):
        r=evaluate(self.plan())
        self.assertEqual(r["daily_total_eur"],132)
        self.assertEqual(r["pass_total_eur"],108)
        self.assertEqual(r["pass_savings_eur"],24)
        self.assertEqual(r["pass_eur_per_available_km_day"],1.08)

    def test_unknown_entitlement(self):
        p=self.plan()
        p["visits"][0]["pass_eligible"]=None
        self.assertIsNone(evaluate(p)["pass_total_eur"])

    def test_excluded_day(self):
        p=self.plan()
        p["visits"][0]["pass_eligible"]=False
        self.assertEqual(evaluate(p)["pass_and_supplements_eur"],147)

    def test_unknown_availability(self):
        p=self.plan()
        p["visits"][0]["available_km"]=None
        self.assertIsNone(evaluate(p)["daily_eur_per_available_km_day"])

    def test_zero_availability(self):
        p=self.plan()
        for v in p["visits"]:
            v["available_km"]=0
        self.assertIsNone(evaluate(p)["daily_eur_per_available_km_day"])

    def test_unknown_travel(self):
        p=self.plan()
        p["visits"][0]["parking_eur"]=None
        self.assertIsNone(evaluate(p)["daily_total_eur"])

    def test_duplicate_day(self):
        p=self.plan()
        p["visits"].append(p["visits"][0])
        with self.assertRaises(ValueError):
            evaluate(p)
