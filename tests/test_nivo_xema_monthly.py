import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nivo_xema_monthly as m  # noqa: E402


def fake(skip=(), down=False, empty=(), units="°C", unstated=(), recover=False):
    calls = []

    def acquire(url, out, report, name):
        if name == "xema-variables.json":
            report[name] = {"status": "RAW_CAPTURED"}
            return json.dumps([{"codi_variable": "32", "unitat": units}, {"codi_variable": "33", "unitat": "%"}]).encode()
        calls.append(name)
        _, station, year, month = name[:-5].split("-")
        if down or (name in skip and not (recover and calls.count(name) > 1)):
            report[name] = {"status": "UNKNOWN"}
            return None
        report[name] = {"status": "RAW_CAPTURED"}
        if name in empty:
            return b"[]"
        t, rows = datetime(int(year), int(month), 1), []
        while t.month == int(month):
            rows += [{"codi_estacio": station, "codi_variable": c, "data_lectura": t.isoformat(),
                      "valor_lectura": v, "codi_estat": "V", "codi_base": "SH"} for c, v in (("32", "-5"), ("33", "80"))]
            t += timedelta(minutes=30)
        if name in unstated:
            del rows[0]["codi_estat"]
        return json.dumps(rows).encode()
    return acquire, calls


class MonthlyTests(unittest.TestCase):
    def run_capture(self, **kw):
        acquire, calls = fake(**kw)
        with tempfile.TemporaryDirectory() as d:
            return m.capture(Path(d)/"x", acquire), calls

    def test_december_rolls_to_next_year(self):
        where = parse_qs(urlsplit(m.month_url("YN", 2023, 12)).query)["$where"][0]
        self.assertIn(">= '2023-12-01T00:00:00'", where)
        self.assertIn("< '2024-01-01T00:00:00'", where)

    def test_full_years_keep_yearly_denominator(self):
        report, calls = self.run_capture()
        self.assertEqual(len(calls), 72)
        self.assertEqual({r["status"] for r in report["years"].values()}, {"REDUCED"})
        self.assertEqual(report["years"]["YN-2024"]["reduction"]["planned_hours"], 8784)
        self.assertEqual(report["years"]["YN-2024"]["reduction"]["coverage"], 1)

    def test_missing_month_leaves_only_its_year_unknown(self):
        report, calls = self.run_capture(skip=("xema-YN-2023-04.json",))
        self.assertEqual(report["years"]["YN-2023"], {"status": "UNKNOWN", "missing_months": [4], "empty_months": []})
        self.assertEqual(calls.count("xema-YN-2023-04.json"), 2)
        self.assertEqual(report["years"]["YN-2024"]["status"], "REDUCED")

    def test_second_attempt_recovers_a_timeout(self):
        report, calls = self.run_capture(skip=("xema-VS-2023-08.json",), recover=True)
        self.assertEqual(len(calls), 73)
        self.assertEqual(report["years"]["VS-2023"]["status"], "REDUCED")
        self.assertEqual(report["sources"]["xema-VS-2023-08.json"]["attempt"], 2)

    def test_empty_month_lowers_coverage_without_hiding_it(self):
        row = self.run_capture(empty=("xema-YN-2023-04.json",))[0]["years"]["YN-2023"]
        self.assertEqual((row["status"], row["empty_months"]), ("REDUCED", [4]))
        self.assertAlmostEqual(row["reduction"]["coverage"], 1-720/8760)

    def test_reading_without_status_is_rejected_not_assumed_valid(self):
        row = self.run_capture(unstated=("xema-YN-2023-04.json",))[0]["years"]["YN-2023"]
        self.assertEqual((row["status"], row["readings_without_status"]), ("REDUCED", 1))
        self.assertEqual(row["reduction"]["rejections"], {"duplicate_or_not_V": 1})
        self.assertEqual(row["reduction"]["known_hour_pairs"], 8759)

    def test_unverified_units_block_every_year(self):
        report, _ = self.run_capture(units="K")
        self.assertEqual({r["status"] for r in report["years"].values()}, {"UNKNOWN"})

    def test_null_timestamp_is_an_invalid_month(self):
        with self.assertRaises(ValueError):
            m.parse_month(b'[{"data_lectura": null}]', 2023, 1)

    def test_unavailable_service_is_not_hammered(self):
        report, calls = self.run_capture(down=True)
        self.assertEqual(len(calls), m.MAX_FAILURES)
        self.assertEqual({r["status"] for r in report["years"].values()}, {"UNKNOWN"})


if __name__ == "__main__":
    unittest.main()
