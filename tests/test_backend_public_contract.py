"""Offline public API contracts; no HTTP calls."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_backend_public_contract import cors_ok, probe, status_summary, ORIGIN


class PublicBackendContract(unittest.TestCase):
    def test_cors_case_and_both_headers(self):
        headers = {"Access-Control-Allow-Origin": ORIGIN,
                   "Access-Control-Expose-Headers": "X-Meteo-Freshness, X-Meteo-Snapshot"}
        self.assertTrue(cors_ok(headers))
        headers["Access-Control-Expose-Headers"] = "X-Meteo-Freshness"
        self.assertFalse(cors_ok(headers))

    def test_status_distinguishes_stale_and_missing(self):
        out = status_summary({"version": "v", "domains": {"portinatx": {"data_state": "STALE"}}}, "v")
        self.assertEqual(out["data_states"], {"portinatx": "STALE", "pirineo": "UNKNOWN"})
        self.assertFalse(out["domains_present"])
        self.assertFalse(out["both_fresh"])

    def test_malformed_domain_cannot_pass_as_explicit_unknown(self):
        for row in (None, {}, {"data_state": "ok"}, {"data_state": ["FRESH"]}):
            domains = {"portinatx": row, "pirineo": {"data_state": "UNKNOWN"}}
            self.assertFalse(status_summary({"domains": domains}, "v")["states_valid"])
        domains = {key: {"data_state": "UNKNOWN"} for key in ("pirineo", "portinatx")}
        self.assertTrue(status_summary({"domains": domains}, "v")["states_valid"])

    def test_contract_success_does_not_assert_freshness(self):
        def fake(path):
            if path == "/healthz":
                return {"status": "ok", "version": "v", "commit": "abc1234"}, {}
            return {"version": "v", "domains": {"portinatx": {"data_state": "FRESH"},
                                                "pirineo": {"data_state": "STALE"}}}, {
                "Access-Control-Allow-Origin": ORIGIN,
                "Access-Control-Expose-Headers": "X-Meteo-Freshness, X-Meteo-Snapshot"}
        with patch("check_backend_public_contract.expected_version", return_value="v") as version, \
             patch("check_backend_public_contract.compare_commit", return_value=(True, "OK")), \
             patch("check_backend_public_contract.last_backend_change", return_value="a"*40) as last:
            result = probe(fake, ref="b"*40)
        last.assert_called_once_with(ref="b"*40)
        version.assert_called_once_with(ref="b"*40)
        self.assertTrue(result["contract_ok"])
        self.assertFalse(result["status"]["both_fresh"])


if __name__ == "__main__":
    unittest.main()
