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

    def test_unknown_is_not_zero(self):
        dias = ["2026-12-11", "2026-12-12"]
        bajo = [{"nieve": {}, "lluvia": {}, "degh": {}, "cub": {d: [0, 24] for d in dias}} for _ in range(3)]
        diario, total = f3.resumen_cota(bajo, dias, 3)  # cota bajo la superficie del modelo
        self.assertEqual(diario, {d: "UNKNOWN" for d in dias})
        self.assertEqual(total["nieve_10d_cm_p10_p50_p90"], "UNKNOWN")
        parcial = [{"nieve": {"2026-12-11": 6.0}, "lluvia": {}, "degh": {},
                    "cub": {"2026-12-11": [12, 24], "2026-12-12": [24, 24]}} for _ in range(3)]
        diario, total = f3.resumen_cota(parcial, dias, 3)
        self.assertEqual(diario["2026-12-11"]["cobertura_perfil"], 0.5)
        self.assertNotIn("cobertura_perfil", diario["2026-12-12"])
        self.assertEqual(diario["2026-12-12"]["nieve_cm_p10_p50_p90"], [0.0, 0.0, 0.0])  # con perfil: cero real
        self.assertEqual(total["cobertura_perfil"], 0.75)
        self.assertEqual(total["p_nieve_10d_ge10cm"], 0.0)

    def test_coverage_needs_profile_and_precip_and_rounds_down(self):
        self.assertTrue(f3.hora_cubierta(-3.0, 0.4))
        self.assertFalse(f3.hora_cubierta(-3.0, None))  # sin precipitación no hay cero que valga
        self.assertFalse(f3.hora_cubierta(None, 0.4))
        casi = [{"nieve": {}, "lluvia": {}, "degh": {}, "cub": {"2026-12-11": [499, 500]}}]
        diario, total = f3.resumen_cota(casi, ["2026-12-11"], 1)
        self.assertEqual(diario["2026-12-11"]["cobertura_perfil"], 0.99)  # 0,998 no se publica como 1
        completo = [{"nieve": {"2026-12-11": 12.0}, "lluvia": {}, "degh": {}, "cub": {"2026-12-11": [24, 24]}}]
        diario, total = f3.resumen_cota(completo, ["2026-12-11"], 1)
        self.assertEqual(total, {"nieve_10d_cm_p10_p50_p90": [12.0, 12.0, 12.0],
                                 "p_nieve_10d_ge10cm": 1.0, "p_nieve_10d_ge30cm": 0.0})


if __name__ == "__main__":
    unittest.main()
