"""F3: piezas del motor de previsión a 10 días (sin red)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("f3", ROOT / "scripts/f3_prevision10d.py")
f3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f3)


class Prevision(unittest.TestCase):
    def test_profile_keeps_inversion_and_unknown_outside(self):
        niv = [(1600, 6.6, 40.0), (3170, -3.0, 40.0)]
        t, _ = f3.perfil_en_cota(1250, 0.5, -3.0, niv, 1700)
        self.assertGreater(t, 5.5)  # por encima de 850 hPa: aire cálido de la dorsal, no gradiente fijo
        self.assertEqual(f3.perfil_en_cota(1250, 0.5, -3.0, niv, 1000), (None, None))
        self.assertEqual(f3.perfil_en_cota(1250, 0.5, -3.0, niv, 3500), (None, None))

    def test_snow_ratio_and_runs(self):
        self.assertEqual([f3.slr(x) for x in (-6, -3, -1, 0.3)], [12, 10, 7, 5])
        self.assertEqual(f3.racha_max([1, 1, 0, 1, 1, 1, 0]), 3)
        self.assertEqual(f3.noche("2026-12-03T18:00"), "2026-12-03")
        self.assertEqual(f3.noche("2026-12-04T05:00"), "2026-12-03")
        self.assertIsNone(f3.noche("2026-12-04T12:00"))


if __name__ == "__main__":
    unittest.main()
