import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alice54_imerg as m  # noqa: E402


class Imerg(unittest.TestCase):
    def setUp(self):
        self.t = m.ranuras()[0]
        self.doc = {"samples": [{"location": {"x": 1.45, "y": 39.05}, "value": "2.5", "resolution": 0.1,
                                 "attributes": {"stdtime": self.t, "variable": "precipitation",
                                                "precipitation": "2.5"}}]}

    def test_periodo_completo(self):
        s = m.ranuras()
        self.assertEqual(len(s), 1008)
        self.assertEqual(s[-1] - s[0], 1007 * m.PASO_MS)

    def test_lee_una_muestra_valida(self):
        self.assertEqual(m.leer_muestras(self.doc, "oeste", {self.t}), {self.t: 2.5})

    def test_rechaza_datos_incoherentes(self):
        with self.assertRaises(ValueError):
            m.leer_muestras(self.doc, "sur", {self.t})
        with self.assertRaises(ValueError):
            m.leer_muestras(self.doc, "oeste", set())
        with self.assertRaises(ValueError):
            m.leer_muestras({"error": {"code": 400}}, "oeste", {self.t})
        for valor in ("-1", "nan"):
            d = copy.deepcopy(self.doc)
            d["samples"][0]["value"] = d["samples"][0]["attributes"]["precipitation"] = valor
            with self.assertRaises(ValueError):
                m.leer_muestras(d, "oeste", {self.t})
        d = copy.deepcopy(self.doc)
        d["samples"] *= 2
        with self.assertRaises(ValueError):
            m.leer_muestras(d, "oeste", {self.t})

    def test_un_hueco_no_es_cero(self):
        h = m.horario([2.0, 4.0, None, 6.0, 0.0, 0.0])
        self.assertEqual(h, [3.0, None, 0.0])
        self.assertEqual(m.suma(h), (3.0, 2, 3))

    def test_correlacion_ignora_huecos(self):
        self.assertEqual(m.correlacion([1, 2, 3, None], [2, 4, 6, 9]), 1.0)
        self.assertIsNone(m.correlacion([1, None], [1, 2]))


if __name__ == "__main__":
    unittest.main()
