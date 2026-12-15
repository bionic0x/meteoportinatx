"""Experimento de recalibración del relieve: el resultado está publicado y no toca el modelo operativo (sin red)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/datos/experimentos/recalibracion-relieve-2026-12.json"


class Experimento(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(RES.read_text(encoding="utf-8"))

    def test_aplicada_la_configuracion_elegida(self):
        """El relieve operativo lleva la configuración «elegida» del experimento, documentada en el JSON."""
        self.assertEqual(self.r["estado"], "EXPERIMENTAL")
        e = self.r["elegido_cota_fisica"]
        m = json.loads((ROOT / "src/pirineo_orografia.json").read_text(encoding="utf-8"))["modelo"]
        self.assertAlmostEqual(m["humedad_por_sector"]["45"]["Cw"], 0.0035 * e["f_ne"], places=9)
        self.assertAlmostEqual(m["humedad_por_sector"]["90"]["Cw"], 0.006 * e["f_e"], places=9)
        self.assertEqual(m["humedad_por_sector"]["135"]["Cw"], 0.007)                 # el SE no cambia
        self.assertEqual(m["tau_c_s"], 1000.0)
        self.assertEqual({k for k, v in m["tau_f_s"].items() if v == e["tau_f"]}, {"0.0", "292.5", "315.0", "337.5"})
        self.assertIn("EXPERIMENTO-RECALIBRACION-RELIEVE", m["calibracion"]["documento"])

    def test_el_contraste_publicado_coincide_con_la_prediccion(self):
        """Tras aplicar, el contraste del bloque empírico reproduce lo que predijo el experimento."""
        emp = json.loads((ROOT / "src/pirineo_saber_local.json").read_text(encoding="utf-8"))["empirico"]["estaciones"]
        for k, rho in self.r["elegido_cota_fisica"]["xema"].items():
            self.assertAlmostEqual(emp[k]["contraste_modelo"]["spearman"], rho, delta=0.03, msg=k)

    def test_reproduce_el_modelo_actual(self):
        for k, v in self.r["reproduccion_modelo_actual"].items():
            self.assertLessEqual(v["max_dif_mmh"], 0.1, k)

    def test_validacion_dejando_una_estacion_fuera(self):
        loso = self.r["loso"]
        self.assertEqual(set(loso), {"Z3", "Z9", "DG", "ZC"})
        for k, v in loso.items():
            self.assertLessEqual(v["elegido_con_las_otras"]["tau_f"], self.r["loso_cota_tau_f"], k)
        self.assertGreater(self.r["loso_media_elegido"], self.r["loso_media_actual"])

    def test_control_independiente_registrado(self):
        self.assertGreaterEqual(len(self.r["control_mf"]), 10)
        e = self.r["elegido_cota_fisica"]
        self.assertLessEqual(e["mf_empeoran"], e["mf_mejoran"])


class ContrasteIndependiente(unittest.TestCase):
    def test_sin_ajuste_y_configuraciones_fijadas(self):
        r = json.loads((ROOT / "docs/datos/experimentos/contraste-nivosas-2026-12.json").read_text(encoding="utf-8"))
        self.assertEqual(r["estado"], "EXPERIMENTAL")
        self.assertEqual(r["configuraciones"]["elegida"], {"f_ne": 0.1, "f_e": 0.5, "tau_f": 2500.0})
        self.assertGreaterEqual(len(r["rho_por_estacion"]), 3)
        import importlib.util
        spec = importlib.util.spec_from_file_location("efi", ROOT / "scripts/saber_local_eficiencia.py")
        efi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(efi)
        puntos_ajuste = {e["punto"] for e in efi.ESTACIONES.values()}
        puntos_contraste = {e["punto"] for e in r["estaciones"].values()}
        self.assertTrue(puntos_contraste.isdisjoint(puntos_ajuste))                       # no son los puntos de ajuste
        self.assertEqual(sum(k.startswith("rango_") for k in r["configuraciones"]), 7)  # 8 esquinas, una es la elegida


if __name__ == "__main__":
    unittest.main()
