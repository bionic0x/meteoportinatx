"""A1.2b synthetic QC availability regression; never real skill."""
import gzip
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import ledger_station_evidence as e  # noqa: E402

UTC = timezone.utc
START = datetime(2026, 12, 12, tzinfo=UTC)
END = START + timedelta(hours=72)
NOW = END + timedelta(hours=48)
HEADER = "NUM_POSTE;AAAAMMJJHH;LAT;LON;ALTI;T;QT;RR1;QRR1;FXI3S;QFXI3S;FXI;QFXI\n"


def raw(lines):
    return gzip.compress((HEADER + "\n".join(lines) + "\n").encode())


def row(t, tval="-3", qt="1", rain="0", qr="0", gust="5", qg="1", old="8", qo="1"):
    return ";".join(("09024004", t.strftime("%Y%m%d%H"), "42.724167", "1.691",
                     "1781", tval, qt, rain, qr, gust, qg, old, qo))


class Evidence(unittest.TestCase):
    def audit(self, lines):
        return e.audit_rows(raw(lines), ["09024004"], START, END, NOW)["09024004"]

    def test_fixed_denominator_duplicate_and_negative(self):
        lines = [row(START + timedelta(hours=i)) for i in range(72)]
        lines[2] = row(START + timedelta(hours=2), rain="-1")
        lines[3] = row(START + timedelta(hours=3), qt="9")
        lines.append(lines[0])
        lines.append(row(NOW + timedelta(hours=1)))
        result = self.audit(lines)
        self.assertEqual(result["fields"]["T"]["qc01_unique"], 70)
        self.assertEqual(result["fields"]["T"]["duplicate_labels"], 1)
        self.assertEqual(result["fields"]["RR1"]["qc01_unique"], 70)
        self.assertEqual(result["fields"]["RR1"]["invalid_or_missing_value"], 1)
        self.assertEqual(result["latest_label_at"], e.iso(END - timedelta(hours=1)))

    def test_sparse_unknown_and_gust_independence(self):
        r = self.audit([row(START, gust="", qg="")])
        self.assertEqual(r["fields"]["FXI3S"]["qc01_unique"], 0)
        self.assertEqual(r["fields"]["FXI"]["qc01_unique"], 1)
        self.assertEqual(r["fields"]["RR1"]["qc01_unique"], 1)
        self.assertEqual(r["fields"]["RR1"]["missing_labels"], 71)
        self.assertFalse(r["fields"]["RR1"]["coverage_threshold_met"])

    def test_source_failure_no_promotion(self):
        def fail(_):
            raise OSError("offline")
        r = e.probe(NOW, get=fail, root=ROOT, sheets=False)
        self.assertEqual(r["eligible_stations"], 0)
        self.assertFalse(r["campaign_started"])
        self.assertEqual(len(r["non_mf"]), 5)
        self.assertTrue(all(x["status"] == "UNKNOWN" for x in r["departments"].values()))
        self.assertTrue(all(x["status"] == "SOURCE_UNAVAILABLE" for x in r["stations"].values()))

    def test_pdf_receipt_not_verified(self):
        self.assertEqual(e.sheet_receipt(b"%PDF-1.4\n%%EOF\n")["status"], "BYTES_CAPTURED_UNREVIEWED")
        with self.assertRaises(ValueError):
            e.sheet_receipt(b"<html>not a PDF</html>")


if __name__ == "__main__":
    unittest.main()
