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


class FaseNube(unittest.TestCase):
    def test_nodos_miembro_descarta_niveles_incompletos_y_bajo_el_terreno(self):
        niv = [(850, 1450, 3.5, 95), (700, 2950, -6.2, None), (600, 900, -1.0, 90), (500, 5400, -23, 25)]
        nodos = f3.nodos_miembro(1100, 4.0, 95, niv)
        self.assertEqual([round(n["z"]) for n in nodos], [1100, 1450, 5400])   # sin HR y bajo el terreno: fuera
        self.assertTrue(nodos[0]["sfc"])
        self.assertTrue(all(n["Tw"] is not None for n in nodos))
        self.assertEqual(f3.nodos_miembro(None, 4.0, 95, niv), [])              # sin superficie del modelo: sin columna

    def test_resumen_publica_engelante_y_sin_hielo_como_campos_aditivos(self):
        dias = ["2026-12-11"]
        pm = [{"nieve": {"2026-12-11": 2.0}, "lluvia": {}, "degh": {}, "cub": {"2026-12-11": [24, 24]},
               "nieve_prob": {}, "sin_hielo": {"2026-12-11": 1.2}, "engel": {"2026-12-11": 0.8}, "engel_pos": {}} for _ in range(4)]
        diario, _ = f3.resumen_cota(pm, dias, 4)
        d = diario["2026-12-11"]
        self.assertEqual(d["mm_sin_hielo_p50_p90"], [1.2, 1.2])
        self.assertEqual(d["p_engelante_segun_modelo"], 1.0)
        self.assertEqual(d["mm_engelante_p50_p90"], [0.8, 0.8])
        self.assertEqual(d["nieve_cm_solo_glaciacion_probable_p10_p50_p90"], [0.0, 0.0, 0.0])
        # reparto por mecanismo: la hipótesis subenfriada no cuenta como «según el modelo» pero sí como «posible»
        sub = [{**x, "engel": {}, "engel_sub": {"2026-12-11": 0.8}} for x in pm]
        d2 = f3.resumen_cota(sub, dias, 4)[0]["2026-12-11"]
        self.assertEqual(d2["p_engelante_segun_modelo"], 0.0)
        self.assertEqual(d2["p_engelante_subenfriada_sin_capa_calida"], 1.0)
        self.assertEqual(d2["mm_engelante_subenfriada_p50_p90"], [0.8, 0.8])
        self.assertEqual(d2["p_engelante_posible"], 1.0)
        # fracción de la precipitación que cae como nieve (Tw ≤ 0,5 °C en la cota), por miembro y día
        fp = [{**x, "pr_tot": {"2026-12-11": 4.0}, "pr_nv": {"2026-12-11": 1.0}} for x in pm]
        self.assertEqual(f3.resumen_cota(fp, dias, 4)[0]["2026-12-11"]["fraccion_precip_como_nieve"],
                         {"pct_p10_p50_p90": [25.0, 25.0, 25.0], "miembros": 4})
        poca = [{**x, "pr_tot": {"2026-12-11": 0.2}, "pr_nv": {"2026-12-11": 0.2}} for x in pm]
        self.assertEqual(f3.resumen_cota(poca, dias, 4)[0]["2026-12-11"]["fraccion_precip_como_nieve"],
                         "sin_precipitacion_suficiente")         # sin precipitación no hay fracción: UNKNOWN, no 0 ni 1
        # compatibilidad: un resumen antiguo sin esos campos sigue funcionando
        antiguo = [{"nieve": {}, "lluvia": {}, "degh": {}, "cub": {"2026-12-11": [24, 24]}}]
        self.assertEqual(f3.resumen_cota(antiguo, dias, 1)[0]["2026-12-11"]["p_engelante_segun_modelo"], 0.0)



class TestNivelesAusentes(unittest.TestCase):
    def test_dato_tolera_serie_vacia(self):
        self.assertIsNone(f3.dato([], 0, 0))
        self.assertIsNone(f3.dato([[1.0]], 0, 5))
        self.assertEqual(f3.dato([[1.0, 2.0]], 0, 1), 2.0)



if __name__ == "__main__":
    unittest.main()
