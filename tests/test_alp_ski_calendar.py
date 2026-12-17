import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ski_calendar import optimize

class CalendarTests(unittest.TestCase):
    def row(self,d="2026-12-17",domain="a",km=30,**kw):
        return dict(date=d,domain=domain,available_km=km,nominal_km=100,
                    quality_score=.8,risk_score=.1,travel_hours=1,roundtrip_km=0,
                    litres_per_100km=6,fuel_eur_l=1.5,tolls_eur=0,parking_eur=0,
                    ticket_eur=40,pass_eligible=True,pass_surcharge_eur=0,
                    availability_basis="hypothesis",quality_basis="hypothesis",risk_basis="hypothesis")|kw
    def spec(self,**kw):
        return dict(start_date="2026-12-17",days=2,visits_required=1,budget_eur=100,
                    pass_cost_eur=60,pricing_mode="daily",weights=dict(km=1,quality=10,risk=10,travel_hours=1),
                    candidates=[self.row(),self.row("2026-12-18",km=50)])|kw
    def test_best(self):
        self.assertEqual(optimize(self.spec())["solution"]["visits"][0]["date"],"2026-12-18")
    def test_budget(self):
        self.assertEqual(optimize(self.spec(budget_eur=20))["status"],"NO_FEASIBLE_CALENDAR")
    def test_owned_pass(self):
        self.assertEqual(optimize(self.spec(pricing_mode="owned_pass",budget_eur=0))["solution"]["total_eur"],0)
    def test_buy_pass(self):
        self.assertEqual(optimize(self.spec(pricing_mode="buy_pass"))["solution"]["total_eur"],60)
    def test_unknown(self):
        r=optimize(self.spec(candidates=[self.row(km=None)]))
        self.assertEqual(r["status"],"NO_FEASIBLE_CALENDAR")
        self.assertEqual(len(r["excluded"]),1)
    def test_unknown_entitlement(self):
        r=optimize(self.spec(pricing_mode="owned_pass",candidates=[self.row(pass_eligible=None)]))
        self.assertIsNone(r["solution"])
    def test_no_double_day(self):
        r=optimize(self.spec(visits_required=2,candidates=[self.row(),self.row(domain="b")]))
        self.assertIsNone(r["solution"])
    def test_limit(self):
        self.assertEqual(optimize(self.spec(max_nodes=1))["status"],"SEARCH_LIMIT")
    def test_risk(self):
        r=optimize(self.spec(candidates=[self.row(km=30,risk_score=0),self.row(domain="b",km=30,risk_score=1)]))
        self.assertEqual(r["solution"]["visits"][0]["domain"],"a")
    def test_not_live(self):
        with self.assertRaises(ValueError):
            optimize(self.spec(candidates=[self.row(availability_basis="operator_snapshot")]))
