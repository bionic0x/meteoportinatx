import datetime as dt
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_xema_inversion_replay as r


def row(t, code="32", value=0, state="V", sid="YN"):
    return {"codi_estacio": sid, "codi_variable": code, "codi_base": "SH",
            "codi_estat": state, "data_lectura": t, "valor_lectura": value}


class TestReplay(unittest.TestCase):
    def test_exact_intersection_and_gap(self):
        a = dt.datetime(2026, 11, 8)
        b = a + r.STEP
        c = b + r.STEP
        d = c + r.STEP
        low = {a: {"32": 0}, b: {"32": 1}, c: {"32": 2}, d: {"32": 0}}
        high = {a: {"32": 2}, b: {"32": 3}, d: {"32": 3}}
        s = r.contrast(low, high)
        self.assertEqual(s["common_temperature_pairs"], 3)
        self.assertEqual(s["only_low"], 1)
        self.assertEqual([e["samples"] for e in s["thresholds"]["0"]["episodes"]], [2, 1])
        self.assertEqual(s["thresholds"]["2"]["positive_pairs"], 1)
        self.assertEqual(s["common_valid_triples_both_stations"], 0)

    def test_duplicates_invalid_and_triple(self):
        t = "2026-11-08T00:00:00"
        a = r.stamp(t)
        rows = [row(t), row(t), row(t, "33", 90), row(t, "34", 900)]
        got, rejected = r.index_rows(rows, "YN", a, a + r.STEP)
        self.assertNotIn("32", got[a])
        self.assertEqual(rejected["32/duplicate"], 1)
        got, _ = r.index_rows([row(t), row(t, "33", 90), row(t, "34", 900)], "YN", a, a+r.STEP)
        self.assertEqual(r.contrast(got, got)["common_valid_triples_both_stations"], 1)
        self.assertEqual(r.contrast(got, {})["state"], "UNKNOWN")

    def test_out_of_window(self):
        a = r.stamp("2026-11-08T00:00:00")
        with self.assertRaises(ValueError):
            r.index_rows([row("2026-11-08T01:00:00")], "YN", a, a+r.STEP)


class DurableReplayGuard(unittest.TestCase):
    def test_archive_restore_is_main_only(self):
        root = Path(__file__).resolve().parents[1]
        text = (root / ".github/workflows/alp-xema-inversion-replay.yml").read_text()
        contract, replay = text.split("\n  replay:", 1)
        self.assertNotIn("secrets.", contract)
        self.assertNotIn("actions/artifacts/", text)
        self.assertIn("github.ref == 'refs/heads/main'", replay)
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'", replay)
        self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'", replay)
        self.assertIn("--restore 17306563302", replay)

class CharacterizationTests(unittest.TestCase):
    def test_denominators_censoring_and_hourly_support(self):
        a = dt.datetime(2026, 11, 8)
        pairs = [(a, 2.0), (a+r.STEP, 3.0),
                 (a+3*r.STEP, 2.0), (a+4*r.STEP, -1.0)]
        result = r.characterize(pairs, a, a+6*r.STEP)
        self.assertEqual(result["expected_pairs"], 6)
        self.assertEqual(result["missing_pairs"], 2)
        self.assertEqual(result["hourly"][0]["thresholds"]["0"]["fraction"], 1.0)
        self.assertEqual(result["hourly"][1]["coverage_pct"], 50.0)
        self.assertIsNone(result["hourly"][3]["thresholds"]["0"]["fraction"])
        e = result["thresholds"]["0"]["episodes"]
        self.assertEqual([x["observed_span_minutes"] for x in e], [30, 0])
        self.assertTrue(e[0]["right_censored"])
        self.assertFalse(e[1]["right_censored"])
        self.assertEqual(result["thresholds"]["2"]["positive_pairs"], 1)

    def test_no_data_is_not_zero_frequency(self):
        a = dt.datetime(2026, 11, 8)
        result = r.characterize([], a, a+r.STEP)
        self.assertEqual(result["coverage_pct"], 0)
        self.assertIsNone(result["hourly"][0]["thresholds"]["0"]["fraction"])
        self.assertIsNone(result["thresholds"]["0"]["max_observed_span_minutes"])
