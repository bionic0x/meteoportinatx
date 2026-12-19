from datetime import datetime, timedelta
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_xema_pair_contrast import triples, compare, summary, pressure_closure, RD, G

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


    def test_fixed_lapse_error_is_signed_and_stratified(self):
        low = triples(raw(START), "YN", START, END)
        high = triples(raw(START, "VS", "1"), "VS", START, END)
        result = summary(compare(low, high), 2)["fixed_lapse_spatial_error"]
        self.assertAlmostEqual(result["all"]["bias_c"], -10.904)
        self.assertAlmostEqual(result["upper_warmer"]["mae_c"], 10.904)
        self.assertIsNone(result["upper_not_warmer"]["mae_c"])

    def test_isothermal_dry_closure_and_impossible_vapour_pressure(self):
        import math
        a = (0, 0, 900)
        b = (0, 0, 900 * math.exp(-G * 1216 / (RD * 273.15)))
        dz, error = pressure_closure(a, b, 1216)
        self.assertAlmostEqual(dz, 1216)
        self.assertAlmostEqual(error, 0)
        self.assertEqual(pressure_closure((59, 100, 201), (0, 50, 770), 1216)[0] is None,
                         False)  # high humidity alone is not a failure
        self.assertEqual(pressure_closure((59, 100, 100), (0, 50, 770), 1216), (None, None))
