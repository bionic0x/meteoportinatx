import json
import sys
import unittest
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import alice54_smap as m  # noqa: E402


class Smap(unittest.TestCase):
    def setUp(self):
        self.d = json.loads((RAIZ / "docs/datos/alice54/smap.json").read_text(encoding="utf-8"))

    def test_peticion_sin_reproyectar(self):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(m.url("L4")).query)
        self.assertIn("lon(1.0:2.1)", q["subset"])
        self.assertFalse({"outputCrs", "interpolation", "scaleSize"} & set(q))
        self.assertIn("Geophysical_Data/sm_rootzone", q["variable"][0])

    def test_l3_pasa_pero_no_mide_en_ibiza(self):
        s = self.d["L3"]
        self.assertEqual(len(s), 42)
        self.assertGreater(sum(x["celdas_observadas"] > 0 for x in s), 10)
        self.assertEqual(sum(x["celdas_con_humedad"] for x in s), 0)

    def test_l4_completo_y_sin_huecos(self):
        s = self.d["L4"]
        self.assertEqual(len({x["utc"] for x in s}), 169)
        self.assertFalse([x for x in s if None in x.values()])

    def test_agua_retenida(self):
        self.assertEqual(m.retenido_mm(0.1, 0.2, 0.15), (100.0, 50.0, 0.5))
        with self.assertRaises(ValueError):
            m.retenido_mm(0.2, 0.2, 0.2)


if __name__ == "__main__":
    unittest.main()
