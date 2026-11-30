"""Previsión experimental: núcleo de ventanas por miembro (sin red)."""
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import nwp_experimental_10d as x  # noqa: E402

UTC = timezone.utc


def row(n_members=12, cold=True, gap=False):
    t0 = datetime(2026, 11, 30, 0, tzinfo=UTC)
    times = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(48)]
    base = -8.0 if cold else 2.0
    h = {"time": times, "temperature_2m": [base] * 48, "dew_point_2m": [base - 1] * 48}
    for m in range(1, n_members):
        h[f"temperature_2m_member{m:02d}"] = [base] * 48
        h[f"dew_point_2m_member{m:02d}"] = [base - 1] * 48
    if gap:
        h["temperature_2m"][20] = None
    return {"hourly": h}


class Core(unittest.TestCase):
    def test_members_include_control(self):
        self.assertEqual(len(x.members(row()["hourly"], "temperature_2m")), 12)

    def test_cold_night_all_thresholds(self):
        res = x.model_windows(row(), 1900, date(2026, 11, 30))
        night = res["2026-11-30"]
        self.assertEqual((night["-2"], night["-4"], night["-6"]), (1.0, 1.0, 1.0))
        self.assertEqual(night["miembros"], 12)
        self.assertNotIn("2026-12-01", res)                  # noche incompleta en la serie: no se emite

    def test_mild_night_zero_and_gap_excludes_member(self):
        self.assertEqual(x.model_windows(row(cold=False), 1900, date(2026, 11, 30))["2026-11-30"]["-2"], 0.0)
        self.assertEqual(x.model_windows(row(gap=True), 1900, date(2026, 11, 30))["2026-11-30"]["miembros"], 11)

    def test_too_few_members_no_output(self):
        self.assertEqual(x.model_windows(row(n_members=5), 1900, date(2026, 11, 30)), {})

    def test_family_then_uniform_combination(self):
        per = {"ecmwf_ifs025_ensemble": {"p": {"n": {"-2": 1.0, "-4": 0.5, "-6": 0.0}}},
               "ecmwf_aifs025_ensemble": {"p": {"n": {"-2": 0.5, "-4": 0.5, "-6": 0.0}}},
               "gem_global_ensemble": {"p": {"n": {"-2": 0.0, "-4": 0.0, "-6": 0.0}}}}
        c = x.combine(per)["p"]["n"]
        self.assertEqual(c["familias"]["ecmwf"]["-2"], 0.75)
        self.assertEqual(c["conjunto_uniforme"]["-2"], 0.375)  # (0,75 + 0) / 2 familias
        self.assertEqual(c["n_familias"], 2)


if __name__ == "__main__":
    unittest.main()
