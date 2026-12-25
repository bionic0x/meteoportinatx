import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import alice54_tormenta as m  # noqa: E402


class Tormenta(unittest.TestCase):
    def setUp(self):
        self.s = json.loads((RAIZ / "docs/datos/alice54/tormenta.json").read_text(encoding="utf-8"))["serie"]

    def test_escalas(self):
        self.assertEqual(m.interpolar(495, m.MARCAS_TEMP), 0)
        self.assertEqual(m.interpolar(0, m.MARCAS_TEMP), -80)
        self.assertAlmostEqual(m.interpolar(392, m.MARCAS_RAYOS), 10.5)
        self.assertEqual(m.interpolar(999, m.MARCAS_RAYOS), 20)

    def test_serie_completa_y_ordenada(self):
        t = [o["utc"] for o in self.s]
        self.assertEqual(t, [f"{x:%Y-%m-%dT%H:%M}Z" for x in m.instantes(5)])

    def test_la_hora_maxima_de_lluvia_tiene_rayos_encima(self):
        v = [o["destellos_max_15km"] for o in self.s if "2025-10-12T06:00Z" <= o["utc"] < "2025-10-12T07:00Z"]
        self.assertEqual(len(v), 12)
        self.assertTrue(all(x is not None and x >= 10 for x in v))


if __name__ == "__main__":
    unittest.main()
