"""Offline A1.2 evidence checks; never assert live availability."""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import ledger_station_catalog as c  # noqa: E402


class Candidates(unittest.TestCase):
    def setUp(self):
        self.catalog = c.load_candidates(ROOT)
        self.stations = {s["station_id"]: s for s in self.catalog["stations"]}

    def test_inventory_evidence_and_no_admission(self):
        self.assertEqual(len(self.stations), 17)
        report = c.audit_catalog(ROOT)
        self.assertEqual(report["eligible"], 0)
        self.assertEqual(report["g1"], "PENDING")
        self.assertFalse(report["campaign_started"])
        self.assertEqual(len(report["variable_audit"]), 51)
        self.assertTrue(all(r["status"] == "BLOCKED" for r in report["variable_audit"]))

    def test_geographic_and_historical_coverage_not_qc(self):
        s = self.stations["mf-66067402"]
        self.assertEqual(s["historical_coverage"]["T"]["mean_completeness"], 1)
        self.assertEqual(s["historical_coverage"]["precip"]["mean_completeness"], 0)
        self.assertIn("RECENT_QC_COVERAGE_NOT_VERIFIED", c.candidate_blockers(
            s, self.catalog["policies"][s["source_policy"]], "temperature_c"))
        self.assertEqual(self.stations["mf-66147402"]["priority"], "RESERVE")
        self.assertEqual(self.stations["xema-DP"]["country"], "ES")

    def test_xema_aggregation_and_unverified_licenses(self):
        s = self.stations["xema-DP"]
        p = self.catalog["policies"][s["source_policy"]]
        self.assertEqual(p["variables"]["temperature_c"]["aggregation"], "MEAN")
        self.assertEqual(p["qc_accept"], ["V"])
        self.assertIn("BLOCKED_A1_AGGREGATION", c.candidate_blockers(s, p, "temperature_c"))
        self.assertIn("LICENSE_PENDING", c.candidate_blockers(s, p, "precipitation_mm"))
        self.assertIn("QC_PENDING", c.candidate_blockers(self.stations["aemet-9585"],
                      self.catalog["policies"]["aemet-conventional-v1"], "temperature_c"))

    def test_no_inferred_admission_even_with_filled_metadata(self):
        s = copy.deepcopy(self.stations["mf-09024004"])
        s.update(station_version="v1", altitude_datum="verified", active_from="2020-01-01",
                 station_sheet_sha256="a"*64, instrument_height_m={"temperature_c": 2})
        p = copy.deepcopy(self.catalog["policies"]["mf-hor-v1"])
        p["variables"]["temperature_c"]["status"] = "VERIFIED"
        self.assertEqual(c.candidate_blockers(s, p, "temperature_c"),
                         ["CANDIDATE_NOT_FROZEN", "RECENT_QC_COVERAGE_NOT_VERIFIED"])


if __name__ == "__main__":
    unittest.main()
