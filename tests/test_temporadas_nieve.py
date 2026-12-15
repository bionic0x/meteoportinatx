"""Temporadas análogas: piezas puras del cálculo (sin red)."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tn", ROOT / "scripts/temporadas_nieve.py")
tn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tn)


class Temporadas(unittest.TestCase):
    def test_season_assignment(self):
        self.assertEqual(tn.temporada("1996-11-01"), 1996)
        self.assertEqual(tn.temporada("1997-04-30"), 1996)
        self.assertIsNone(tn.temporada("1997-05-01"))
        self.assertIsNone(tn.temporada("1997-10-31"))
        self.assertTrue(tn.en_dic_abr("1997-01-15"))
        self.assertFalse(tn.en_dic_abr("1996-11-15"))
        self.assertEqual(tn.etiqueta(1996), "1996-97")
        self.assertEqual(tn.etiqueta(1999), "1999-00")

    def test_xema_snow_depth_units(self):
        # mm hasta el 14-11-2021, cm desde el 15-11-2021 (mismo corte que scripts/sepi/fetch_data.py)
        self.assertAlmostEqual(tn.gneu_cm("2014-02-10", 785), 78.5)
        self.assertAlmostEqual(tn.gneu_cm("2021-11-14", 300), 30.0)
        self.assertEqual(tn.gneu_cm("2021-11-15", 30), 30)
        self.assertEqual(tn.gneu_cm("2026-02-01", 115), 115)

    def test_rank_and_correlations(self):
        v = {"a": 10, "b": 30, "c": 30, "d": 5}
        self.assertEqual(tn.puesto(v, "b"), 1)
        self.assertEqual(tn.puesto(v, "c"), 1)  # empate comparte puesto
        self.assertEqual(tn.puesto(v, "a"), 3)
        self.assertEqual(tn.puesto(v, "d", mayor_primero=False), 1)
        self.assertEqual(tn.rangos([3, 1, 2, 2]), [4.0, 1.0, 2.5, 2.5])
        self.assertAlmostEqual(tn.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(tn.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertIsNone(tn.pearson([1, 1, 1], [1, 2, 3]))  # varianza nula: sin correlación, no 0

    def test_aemet_fields(self):
        self.assertEqual(tn.mes_aemet("1957-1"), "1957-01")
        self.assertEqual(tn.mes_aemet("1996-12"), "1996-12")
        self.assertIsNone(tn.mes_aemet("1996-13"))  # resumen anual
        self.assertIsNone(tn.mes_aemet(None))
        self.assertEqual(tn.numero("Ip"), 0.0)  # inapreciable
        self.assertEqual(tn.numero("12,5"), 12.5)
        self.assertIsNone(tn.numero(""))

    def test_comparable_early_window(self):
        d = {}
        for y in (2024, 2025):
            d.update({f"{y}-11-{i:02d}": 1.0 for i in range(1, 31)})
            d.update({f"{y}-12-{i:02d}": 1.0 for i in range(1, 32)})
        d["2026-11-01"] = 5.0  # temporada en curso con un solo día: no comparable con las demás
        w = tn.acumulado_ventana(d, "2025-12-09")
        self.assertEqual(w, {2024: 39.0, 2025: 39.0})
        self.assertIsNone(tn.redondear(None))

    def test_seasonal_mean_requires_coverage(self):
        d = {f"1997-01-{i:02d}": 10.0 for i in range(1, 32)}
        d.update({f"1997-02-{i:02d}": 20.0 for i in range(1, 29)})
        d["1996-11-20"] = 500.0  # noviembre no entra en la media dic–abr
        m = tn.media_temporada(d, 50)
        self.assertAlmostEqual(m[1996], (31 * 10 + 28 * 20) / 59)
        self.assertEqual(tn.media_temporada(d, 100), {})  # poca cobertura: sin dato, no 0

    def test_committed_data_is_consistent(self):
        base = ROOT / "docs/datos/temporadas"
        r = json.loads((base / "reanalisis.json").read_text(encoding="utf-8"))
        self.assertTrue(r["experimental"])
        self.assertGreaterEqual(r["n_temporadas"], 47)
        for celda in tn.CELDAS:
            p = r["resumen"][celda]["puestos"]["1996-97"]
            # 1996-97: noviembre–enero muy húmedo y febrero–abril el más seco de la serie
            self.assertLessEqual(p["precip_nov_ene_mm"], 2)
            self.assertEqual(p["precip_feb_abr_mm"], r["n_temporadas"])
        x = json.loads((base / "xema.json").read_text(encoding="utf-8"))
        nuria = x["estaciones"]["DG"]["temporadas"]
        self.assertLess(max(v["obs_cm"] for v in nuria.values()), 200)  # sin la corrección saldrían metros
        self.assertEqual(nuria["2025-26"]["puesto_obs"], 1)
        m = json.loads((base / "mf.json").read_text(encoding="utf-8"))
        self.assertEqual(m["estaciones"]["09139001"]["seleccion"]["1997-98"]["puesto"],
                         m["estaciones"]["09139001"]["n_temporadas"])  # L'Hospitalet: 1997-98, la peor


if __name__ == "__main__":
    unittest.main()
