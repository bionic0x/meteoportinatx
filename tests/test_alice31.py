import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import alice31_escorrentia as esc  # noqa: E402
import alice31_sentinel2 as s2  # noqa: E402


class Escorrentia(unittest.TestCase):
    def test_reproduce_el_proyecto(self):
        # Página 42: Pd 254,9 mm -> C 0,61; Pd corregida 280 mm -> C 0,64.
        self.assertAlmostEqual(esc.coeficiente(254.9, 30.8), 0.61, delta=0.005)
        self.assertAlmostEqual(esc.coeficiente(280, 30.8), 0.64, delta=0.005)

    def test_lluvia_bajo_umbral_no_escurre(self):
        self.assertEqual(esc.coeficiente(20, 30.8), 0)
        r = esc.cambio(esc.CUENCAS["barranco_C1"], 20, 2)
        self.assertIsNone(r["aumento_pct"])
        self.assertGreater(r["C_despues"], 0)

    def test_sin_obra_no_hay_cambio(self):
        self.assertEqual(esc.cambio({"total": 10, "obra": 0}, 100, 2)["aumento_pct"], 0)

    def test_pesa_mas_en_c1_y_con_lluvia_moderada(self):
        c1, t = esc.CUENCAS["barranco_C1"], esc.CUENCAS["torrente_principal"]
        for p in esc.LLUVIAS_MM:
            self.assertGreater(esc.cambio(c1, p, 2)["aumento_pct"], esc.cambio(t, p, 2)["aumento_pct"])
        a = [esc.cambio(c1, p, 2)["aumento_pct"] for p in esc.LLUVIAS_MM]
        self.assertEqual(a, sorted(a, reverse=True))

    def test_entradas_invalidas(self):
        for args in ((-1, 30), (100, 0), (float("nan"), 30)):
            with self.assertRaises(ValueError):
                esc.coeficiente(*args)
        with self.assertRaises(ValueError):
            esc.cambio({"total": 1, "obra": 2}, 100, 2)

    def test_escenarios_de_urbanizacion(self):
        self.assertEqual(esc.lamina(20, 30.8), 0)
        self.assertAlmostEqual(esc.lamina(100, 20), 80 ** 2 / 180)
        for c in esc.UA06_M2:
            for p in esc.LLUVIAS_MM:
                v = {e: esc.volumen(c, e, p) for e in ("pinar", *esc.ESCENARIOS)}
                self.assertLess(v["pinar"], v["construido_con_suds"])
                self.assertLess(v["construido_con_suds"], v["construido"])
        with self.assertRaises(ValueError):
            esc.superficies("barranco_C1", "otro")

    def test_suds_no_retiene_mas_de_lo_declarado(self):
        for c, a in esc.UA06_M2.items():
            duro = a["calles"] + sum(a[n] * (1 - j) for n, (_, j) in esc.PARCELAS.items())
            for p in esc.LLUVIAS_MM:
                dif = esc.volumen(c, "construido", p) - esc.volumen(c, "construido_con_suds", p)
                self.assertLessEqual(dif, duro * esc.RETENCION_SUDS_MM / 1000 + 1e-6)

    def test_resultado_publicado_al_dia(self):
        guardado = json.loads((ROOT / "docs/datos/alice31/escorrentia.json").read_text(encoding="utf-8"))
        self.assertEqual(guardado, json.loads(json.dumps(esc.informe())))
        self.assertFalse(guardado["operational"])


class Sentinel(unittest.TestCase):
    def test_url_acotada(self):
        self.assertTrue(s2.url("S2C_20250809", "B04").endswith("/2025/8/S2C_31SCD_20250809_0_L2A/B04.tif"))
        for e, b in (("S2C_2025", "B04"), ("../x", "B04"), ("S2C_20250809", "TCI")):
            with self.assertRaises(ValueError):
                s2.url(e, b)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy no instalado")
    def test_sin_dato_no_es_perdida(self):
        import numpy as np
        antes = np.full((130, 120), 0.5)
        despues = antes.copy()
        despues[60, 50] = 0.2       # dentro de la obra
        despues[61, 50] = np.nan    # sin dato
        despues[60, 110] = 0.2      # fuera de la obra
        self.assertEqual(int(s2.mascara_perdida(antes, despues).sum()), 1)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy no instalado")
    def test_nubes(self):
        import numpy as np
        r, n = np.full((10, 10), 1000, "uint16"), np.full((10, 10), 3000, "uint16")
        scl = np.full((10, 10), 4)
        scl[0, 0] = 9
        v = s2.ndvi(r, n, scl)
        self.assertTrue(np.isnan(v[0, 0]))
        self.assertAlmostEqual(v[5, 5], 0.5)
        scl[:3] = 9
        self.assertIsNone(s2.ndvi(r, n, scl))


if __name__ == "__main__":
    unittest.main()
