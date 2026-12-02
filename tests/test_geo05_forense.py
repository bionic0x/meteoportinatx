"""GEO-05 E5: noches 17–09 UTC, horas bajo umbral y Tw desde HR (sin red)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gf", ROOT / "scripts/geo05_forense.py")
gf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gf)


class Forense(unittest.TestCase):
    def test_night_assignment(self):
        self.assertEqual(gf.noche_de("2026-11-27T18:00"), "2026-11-27")
        self.assertEqual(gf.noche_de("2026-11-28T03:00"), "2026-11-27")
        self.assertIsNone(gf.noche_de("2026-11-28T12:00"))

    def test_hours_below_and_unknown_kept_apart(self):
        s = [("2026-11-27T20:00", -5.0), ("2026-11-27T21:00", -3.0), ("2026-11-27T22:00", None), ("2026-11-28T12:00", -9.0)]
        c = gf.horas_bajo_umbral(s)["2026-11-27"]
        self.assertEqual((c[-2.0], c[-4.0], c["n"], c["UNKNOWN"]), (2, 1, 2, 1))

    def test_incomplete_night_is_partial(self):
        self.assertEqual(gf.estado_noche(6), "PARCIAL")
        self.assertEqual(gf.estado_noche(12), "OK")
        self.assertEqual(gf.estado_noche(0), "UNKNOWN")

    def test_tw_from_rh(self):
        self.assertAlmostEqual(gf.tw_desde_hr(0.0, 100.0, 2000), 0.0, delta=0.05)
        self.assertLess(gf.tw_desde_hr(0.0, 40.0, 2000), -3.0)
        self.assertIsNone(gf.tw_desde_hr(None, 50.0, 2000))


if __name__ == "__main__":
    unittest.main()
