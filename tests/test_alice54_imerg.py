import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alice37_hidrograma as h  # noqa: E402
import alice54_imerg as m  # noqa: E402
import alice54_imerg_nativo as nativo  # noqa: E402

DATOS = Path(__file__).resolve().parents[1] / "docs/datos/alice54/imerg-early.json"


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

    def test_datos_publicados(self):
        r = json.loads(DATOS.read_text(encoding="utf-8"))["intensidad"]
        for v in r.values():
            self.assertEqual(len(v), 1008)
            huecos = [i for i, x in enumerate(v) if x is None]
            self.assertEqual(huecos, [36 + 48 * d for d in range(1, 21)])   # 18:00 UTC, desde el 25-09

    def test_la_estacion_encaja_con_hora_local(self):
        r = m.horario(json.loads(DATOS.read_text(encoding="utf-8"))["intensidad"]["oeste"])
        c = {d: m.correlacion(r[384 - d:456 - d], h.serie()) for d in range(-3, 5)}
        self.assertEqual(max(c, key=c.get), 2)

    def test_late_completo_y_early_recuperado(self):
        d = json.loads((DATOS.parent / "imerg-late.json").read_text(encoding="utf-8"))
        e = json.loads(DATOS.read_text(encoding="utf-8"))["intensidad"]
        for c, v in d["intensidad"].items():
            self.assertEqual(len(v), 1008)
            self.assertNotIn(None, v)
            huecos = {str(i) for i, x in enumerate(e[c]) if x is None}
            self.assertEqual(set(d["early_intervalos_recuperados"][c]), huecos)

    def test_nombre_nativo(self):
        n = "GPM_3IMERGHHL.07_3B-HHR-L.MS.MRG.3IMERG.20250924-S000000-E002959.0000.V07B_subsetted.nc4"
        self.assertEqual(nativo.instante(n), ("L", m.ranuras()[0]))
        with self.assertRaises(ValueError):
            nativo.instante("otro.nc4")


if __name__ == "__main__":
    unittest.main()
