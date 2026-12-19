import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from report_meta_acquisition import summarize


class MetaAcquisitionAudit(unittest.TestCase):
    def fixture(self):
        return {"fuentes": {"meta_15d": "ok · PARTIAL"}}, {
            "issued_utc": "2026-12-19T11:00:00Z",
            "acquisition": {
                "ensemble": {"requested": 3, "available": 1, "rate_limited": 0, "deferred": 0},
                "deterministic": {"requested": 5, "available": 0, "rate_limited": 1, "deferred": 4}},
            "sources": {
                "a": {"kind": "ensemble", "state": "OK"},
                "b": {"kind": "ensemble", "state": "UNKNOWN"},
                "c": {"kind": "ensemble", "state": "UNKNOWN"},
                "d": {"kind": "deterministic", "state": "UNKNOWN", "reason": "RATE_LIMITED", "http_status": 429},
                **{str(i): {"kind": "deterministic", "state": "UNKNOWN", "reason": "QUOTA_BACKOFF"} for i in range(4)}
            }}

    def test_new_and_cached(self):
        core, ext = self.fixture()
        result = summarize(core, ext)
        self.assertTrue(result["new_acquisition"])
        self.assertEqual(result["scopes"]["deterministic"]["rate_limited"], 1)
        self.assertEqual(result["scopes"]["deterministic"]["deferred"], 4)
        self.assertEqual(result["scopes"]["ensemble"]["other_unavailable"], 2)
        core["fuentes"]["meta_15d"] = "caché 12 min · PARTIAL"
        self.assertFalse(summarize(core, ext)["new_acquisition"])
        self.assertEqual(summarize(core, ext)["provenance"], "CACHED")

    def test_missing_and_inconsistent_fail_unknown(self):
        self.assertEqual(summarize({}, {})["state"], "UNKNOWN")
        core, ext = self.fixture()
        ext["sources"]["d"]["http_status"] = 503
        self.assertEqual(summarize(core, ext)["state"], "UNKNOWN")

    def test_negative_or_bool_count_rejected(self):
        core, ext = self.fixture()
        ext["acquisition"]["ensemble"]["available"] = True
        self.assertEqual(summarize(core, ext)["state"], "UNKNOWN")
