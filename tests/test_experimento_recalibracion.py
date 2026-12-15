"""Experimento de recalibración del relieve: el resultado está publicado y no toca el modelo operativo (sin red)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/datos/experimentos/recalibracion-relieve-2026-12.json"


class Experimento(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(RES.read_text(encoding="utf-8"))

    def test_no_aplicado_y_modelo_intacto(self):
        self.assertEqual(self.r["estado"], "EXPERIMENTAL")
        moist = json.loads((ROOT / "src/pirineo_orografia.json").read_text(encoding="utf-8"))["modelo"]
        self.assertEqual(moist["tau_s"], 1000.0)
        self.assertEqual(moist["humedad_por_sector"]["45"]["Cw"], 0.0035)
        self.assertEqual(moist["humedad_por_sector"]["90"]["Cw"], 0.006)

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


if __name__ == "__main__":
    unittest.main()
