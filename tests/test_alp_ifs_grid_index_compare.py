import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_ifs_grid_index_compare as p


def record(param, level, step=9):
    return {"date": "20261218", "time": "0600", "stream": "oper",
            "type": "fc", "levtype": "pl", "step": str(step),
            "param": param, "levelist": str(level)}


def encoded(records):
    return "\n".join(json.dumps(r) for r in records).encode()


class GridIndex(unittest.TestCase):
    def test_candidate_requires_thermal_humidity_height(self):
        r = [record(k, 850) for k in ("t", "q", "gh")]
        r += [record(k, 800) for k in ("t", "r", "z")]
        r += [record("t", 750)]
        d = p.summarize(encoded(r), 9)
        self.assertEqual(d["candidate_levels_hpa"], [800, 850])
        self.assertEqual(d["target_availability"]["750"], "INCOMPLETE_OR_ABSENT")
        self.assertFalse(d["field_values_verified"])

    def test_bad_lead_and_duplicate_rejected(self):
        r = record("t", 850)
        with self.assertRaises(ValueError):
            p.summarize(encoded([r, r]), 9)
        with self.assertRaises(ValueError):
            p.summarize(encoded([record("t", 850, 12)]), 9)

    def test_rate_limit_stops_second_request(self):
        calls = []
        def get(url):
            calls.append(url)
            raise HTTPError(url, 429, "limited", {}, None)
        with tempfile.TemporaryDirectory() as td, patch.object(p, "baseline", return_value={9: {}, 12: {}}):
            d = p.run(Path("unused"), Path(td), get=get)
            self.assertEqual(len(calls), 1)
            self.assertEqual(d["steps"]["9"]["http_status"], 429)
            self.assertEqual(d["steps"]["12"]["state"], "NOT_REQUESTED_AFTER_RATE_LIMIT")
            self.assertIsNone(d["steps"]["12"]["added_candidate_levels_hpa"])
            self.assertFalse(d["operational_release_ready"])

    def test_missing_index_is_unknown_not_empty_inventory(self):
        def get(url):
            raise HTTPError(url, 404, "missing", {}, None)
        with tempfile.TemporaryDirectory() as td, patch.object(p, "baseline", return_value={9: {}, 12: {}}):
            d = p.run(Path("unused"), Path(td), get=get)
            self.assertEqual(d["index_attempts"], 2)
            self.assertEqual(d["steps"]["9"]["state"], "UNKNOWN")
            self.assertIsNone(d["steps"]["9"]["added_candidate_levels_hpa"])


if __name__ == "__main__":
    unittest.main()
