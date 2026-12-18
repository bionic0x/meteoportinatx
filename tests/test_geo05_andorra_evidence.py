"""Offline data-contract regressions; no scientific skill claim."""
import json
import unittest
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "docs/datos/innivacion/andorra-20261218.json"


class AndorraEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(DATA.read_text(encoding="utf-8"))
        self.domains = {d["id"]: d for d in self.data["domains"]}

    def test_domain_scope_and_units(self):
        self.assertEqual(len(self.data["domains"]), 3)
        self.assertEqual(set(self.domains), {"grandvalira", "ordino-arcalis", "pal-arinsal"})
        self.assertEqual(self.domains["grandvalira"]["nominal_water_flow_m3_h"], 6250)
        self.assertEqual(self.domains["grandvalira"]["nominal_simultaneous_guns"], 795)
        self.assertEqual(self.domains["ordino-arcalis"]["nominal_water_flow_m3_h"], 950)
        self.assertEqual(self.domains["pal-arinsal"]["nominal_water_flow_m3_h"], 1640)

    def test_reservoir_parts_not_extra(self):
        for d in self.domains.values():
            if d["nominal_storage_m3"] is not None:
                self.assertEqual(d["previous_nominal_storage_m3"] +
                                 sum(b["capacity_m3"] for b in d["new_reservoirs"]),
                                 d["nominal_storage_m3"])
        self.assertEqual(self.domains["grandvalira"]["nominal_storage_m3"], 515000)
        self.assertEqual(self.domains["ordino-arcalis"]["nominal_storage_m3"], 44000)
        self.assertIsNone(self.domains["pal-arinsal"]["nominal_storage_m3"])

    def test_missing_is_not_zero_or_operational(self):
        self.assertFalse(self.data["operational_use"])
        self.assertEqual(self.data["evidence_kind"], "operator_declaration_not_telemetry")
        for d in self.domains.values():
            for field in ("usable_storage_m3", "actual_storage_m3", "refill_m3_h",
                          "site_power_kw", "installed_guns"):
                self.assertIsNone(d[field])
        self.assertEqual(self.data["sector_circuits"], {"SAETDE": None, "ENSISA": None})

    def test_announcements_not_observations(self):
        records = self.data["opening_evidence"]
        for rec in records:
            event = date.fromisoformat(rec["event_date"])
            published = date.fromisoformat(rec["publication_date"])
            self.assertTrue(rec["url"].startswith("https://www.grandvalira.com/"))
            if rec["kind"].startswith("operator_reported"):
                self.assertGreaterEqual(published, event)
            else:
                self.assertLessEqual(published, event)
        self.assertEqual({r["km"] for r in records if r["kind"].startswith("operator_reported")
                          and r["km"] is not None}, {27, 28})
        self.assertEqual({r["km"] for r in records if r["kind"] in ("conditional_target", "announced")
                          and r["km"] is not None}, {34, 41})

    def test_group_scope(self):
        self.assertEqual(self.data["group_only"]["snowmaking_area_percent"], 66)
        for d in self.domains.values():
            self.assertNotIn("snowmaking_area_percent", d)


    def test_spatial_inventory_no_inferred_geometry(self):
        inv = json.loads(DATA.with_name("andorra-assets-20261218.json").read_text(encoding="utf-8"))
        self.assertFalse(inv["operational_use"])
        self.assertEqual(len(inv["assets"]), 7)
        self.assertEqual(len(inv["sectors"]), 7)
        self.assertEqual(inv["hydraulic_edges_status"], "UNKNOWN")
        self.assertEqual(inv["hydraulic_edges"], [])
        assets = {a["id"]: a for a in inv["assets"]}
        self.assertEqual(len(assets), 7)
        for a in assets.values():
            self.assertIsNone(a["coordinates"])
            self.assertIsNone(a["nominal_water_flow_m3_h"])
            if a["associated_asset"]:
                other = assets[a["associated_asset"]]
                self.assertEqual(other["domain"], a["domain"])
                self.assertEqual(other["kind"], "reservoir")
                self.assertEqual(a["kind"], "pump")
        self.assertEqual(sum(a["nominal_storage_m3"] or 0 for a in assets.values()
                             if a["domain"] == "grandvalira"), 145000)
        for sector in inv["sectors"]:
            self.assertIsNone(sector["boundary"])
            self.assertIsNone(sector["circuit_id"])

    def test_holiday_publication_date(self):
        balance = next(r for r in self.data["opening_evidence"]
                       if r["kind"] == "operator_reported_holiday_balance")
        self.assertEqual(balance["publication_date"], "2026-12-08")


if __name__ == "__main__":
    unittest.main()
