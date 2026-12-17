"""AX-E4c retention: complete paired fields, loss direction and UNKNOWN."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_retencion as ar  # noqa: E402


class AxRetention(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.times = [(start + timedelta(hours=i)).isoformat() for i in range(72)]
        self.p = ar.gs.SUPUESTOS["central"]

    def weather(self, t):
        return {"t_c": [t] * 72, "wind_ms": [2] * 72, "precip_mm": [0] * 72}

    def test_cold_and_warm(self):
        cold = ar.layer_retention(self.times, [-8] * 72, self.weather(-6), 2, self.p)
        warm = ar.layer_retention(self.times, [4] * 72, self.weather(6), 2, self.p)
        self.assertGreater(cold["72"]["swe_mm"], warm["72"]["swe_mm"])
        self.assertGreater(cold["72"]["density_kg_m3"], cold["24"]["density_kg_m3"])
        self.assertLessEqual(cold["72"]["swe_mm"], cold["24"]["swe_mm"])

    def test_gap_blocks_later_horizon(self):
        meteo = self.weather(-6)
        meteo["precip_mm"][30] = None
        r = ar.layer_retention(self.times, [-8] * 72, meteo, 2, self.p)
        self.assertIsNotNone(r["24"])
        self.assertIsNone(r["48"])
        self.assertIsNone(r["72"])

    def test_unknown_radiation_and_misalignment(self):
        self.assertIsNone(ar.layer_retention(self.times, [-8] * 72, self.weather(-6), None, self.p)["24"])
        with self.assertRaises(ValueError):
            ar.layer_retention(self.times, [-8] * 71, self.weather(-6), 2, self.p)


if __name__ == "__main__":
    unittest.main()
