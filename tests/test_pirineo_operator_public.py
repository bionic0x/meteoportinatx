import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pirineo_operator_public as op


class TestPublicOperator(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        self.raw = {"domain": "masella", "source_url": op.URLS["masella"], "state": "parsed",
                    "retrieved_at": self.now.isoformat(), "raw_sha256": "a"*64, "raw_file": "private.html",
                    "report": {"semantic": "daily_operator_declaration_not_live", "report_date": "2026-12-18",
                               "pistes_open_declared": 0, "km_open_declared": 12.5,
                               "lifts_running_declared": None, "private_text": "private"}}

    def test_permission_and_projection(self):
        calls = []
        def fetch(domain, folder):
            calls.append(domain)
            return self.raw
        r = op.build(set(), fetch, lambda: self.now)
        self.assertEqual(calls, [])
        self.assertEqual(r["records"]["masella"]["reason"], "public_permission_not_configured")
        r = op.build({"masella", "la-molina"}, fetch, lambda: self.now)
        self.assertEqual(calls, ["masella"])
        row = r["records"]["masella"]
        self.assertEqual(row["state"], "DECLARED_DAILY")
        self.assertEqual(row["pistes_open_declared"], 0)
        self.assertEqual(row["km_open_declared"], 12.5)
        self.assertIsNone(row["lifts_running_declared"])
        self.assertNotIn("private", json.dumps(r))
        self.assertEqual(r["records"]["la-molina"]["reason"], "parser_not_available")

    def test_wrong_date_and_stale_capture(self):
        self.assertEqual(op.project("masella", self.raw, self.now + timedelta(days=1))["state"], "UNKNOWN")
        self.assertEqual(op.project("masella", self.raw, self.now + timedelta(hours=7))["reason"], "invalid_capture_time")
        self.raw["report"]["report_date"] = "2026-12-17"
        row = op.project("masella", self.raw, self.now)
        self.assertEqual(row["reason"], "wrong_day")
        self.assertIsNone(row["pistes_open_declared"])

    def test_invalid_values_and_hash(self):
        self.raw["report"].update(pistes_open_declared=-1, km_open_declared=100, lifts_running_declared=True)
        self.assertEqual(op.project("masella", self.raw, self.now)["state"], "UNKNOWN")
        self.raw["raw_sha256"] = "x"
        self.assertEqual(op.project("masella", self.raw, self.now)["reason"], "missing_evidence_hash")

    def test_stage_preserves_meteorological_data(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            core = {"issued": self.now.isoformat(), "avisos": [{"nivel": "amarillo"}]}
            (folder / "core.json").write_text(json.dumps(core))
            op.stage(folder, {"masella"}, fetch=lambda *_: self.raw, clock=lambda: self.now)
            result = json.loads((folder / "core.json").read_bytes())
            self.assertEqual(result.pop("ski_operator_daily")["schema"], op.SCHEMA)
            self.assertEqual(result, core)


if __name__ == "__main__":
    unittest.main()
