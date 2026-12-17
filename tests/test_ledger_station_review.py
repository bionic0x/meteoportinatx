"""Actual aggregate receipt regression, not a forecast skill claim."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import ledger_station_review as r  # noqa: E402


class Review(unittest.TestCase):
    def test_receipt_counts_and_all_blocked(self):
        q = r.review_queue(ROOT)
        rows = q["review_queue"]
        self.assertEqual(len(rows), 51)
        self.assertEqual(sum(x["coverage_pass"] for x in rows), 19)
        self.assertEqual(sum(x["qc01_unique"] or 0 for x in rows), 1368)
        self.assertTrue(all(x["status"] == "BLOCKED" for x in rows))
        self.assertEqual(q["eligible_stations"], 0)
        self.assertFalse(q["campaign_started"])

    def test_puigmal_conflict_not_silently_corrected(self):
        rows = r.review_queue(ROOT)["review_queue"]
        p = next(x for x in rows if x["station_id"] == "mf-66067402" and x["variable"] == "temperature_c")
        self.assertEqual(p["location"], "CONFLICT")
        self.assertGreater(p["delta_horizontal_m"], 400)
        self.assertEqual(p["delta_altitude_m"], -10)
        self.assertEqual(p["qc01_unique"], 72)
        self.assertIn("LOCATION_CONFLICT", p["reasons"])

    def test_no_substitution_of_zero_and_no_xema_requests(self):
        rows = r.review_queue(ROOT)["review_queue"]
        s = next(x for x in rows if x["station_id"] == "mf-66067402" and x["variable"] == "precipitation_mm")
        self.assertEqual(s["qc01_unique"], 0)  # count, not precipitation value
        self.assertFalse(s["coverage_pass"])
        self.assertTrue(all(x["qc01_unique"] is None for x in rows if x["station_id"].startswith("xema-")))

    def test_refetched_changed_bytes_not_reviewed_as_same_sheet(self):
        fake = b"%PDF-1.4\n%%EOF\n"
        with patch.object(r, "extract_instrument_lines", side_effect=AssertionError("not original bytes")):
            out = r.review_sheets(ROOT, get=lambda _: fake)
        self.assertEqual(len(out), 7)
        self.assertTrue(all(x["status"] == "CHANGED_BYTES_REQUIRES_NEW_RECEIPT" for x in out.values()))


if __name__ == "__main__":
    unittest.main()
