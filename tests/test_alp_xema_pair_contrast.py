from datetime import datetime, timedelta
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_xema_pair_contrast import triples, compare, summary

START = datetime(2026, 1, 1)
END = START + timedelta(hours=1)


def raw(ts, station="YN", temp="-2", state="V"):
    return [{"codi_estacio": station, "codi_variable": code,
             "codi_estat": state, "codi_base": "SH",
             "data_lectura": ts.isoformat(), "valor_lectura": val}
            for code, val in zip(("32", "33", "34"), (temp, "80", "890"))]


class XemaPair(unittest.TestCase):
    def test_duplicates_and_non_valid_rejected(self):
        rows = raw(START) + raw(START + timedelta(minutes=30), state="T")
        self.assertEqual(len(triples(rows, "YN", START, END)), 1)
        self.assertEqual(triples(rows + [rows[0]], "YN", START, END), {})

    def test_match_exact_only_and_sign(self):
        low = triples(raw(START) + raw(START + timedelta(minutes=30)), "YN", START, END)
        high = triples(raw(START, "VS", "1"), "VS", START, END)
        result = summary(compare(low, high), 2)
        self.assertEqual(result["paired_half_hours"], 1)
        self.assertEqual(result["upper_warmer_count"], 1)
        self.assertAlmostEqual(result["median_pair_gradient_c_km"], 3 / 1.216)
        self.assertIsNone(summary([], 2)["median_pair_gradient_c_km"])

    def test_reject_outside_window(self):
        with self.assertRaises(ValueError):
            triples(raw(END), "YN", START, END)
