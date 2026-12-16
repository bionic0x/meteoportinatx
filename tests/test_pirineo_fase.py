"""Fase de la precipitación y glaciación de la nube (Pirineo, EXPERIMENTAL; umbrales = HIPÓTESIS sin calibrar).

Los perfiles son sintéticos y ILUSTRATIVOS: reproducen el patrón descrito por un pronosticador el 11/12/2026
(isocero a ~2000 m, nube sin hielo), no son una validación con observaciones.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo as pi  # noqa: E402
import pirineo_fase as fa  # noqa: E402


def _td(t, rh):
    g = math.log(rh / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def perfil(zs, t2, rh2, niveles, pr=1.0):
    """niveles: [(p hPa, z m, T °C, HR %)]; HR None = dato ausente."""
    h = {"time": ["2026-12-11T12:00"], "precipitation": [pr], "_elevation": zs, "temperature_2m": [t2],
         "dew_point_2m": [_td(t2, rh2) if rh2 else None],
         "surface_pressure": [1013.25 * (1 - 2.25577e-5 * zs) ** 5.25588]}
    for p, z, t, rh in niveles:
        h.update({f"temperature_{p}hPa": [t], f"relative_humidity_{p}hPa": [rh], f"geopotential_height_{p}hPa": [z],
                  f"wind_speed_{p}hPa": [40.0], f"wind_direction_{p}hPa": [340.0]})
    return pi.profile_diag(h)[0]


NUBE_BAJA = [(850, 1450, 3.5, 95), (700, 2950, -6.2, 50), (600, 4150, -14, 30), (500, 5400, -23, 25)]
FRENTE_FRIO = [(850, 1400, 0.5, 98), (700, 2900, -8, 95), (600, 4100, -17, 90), (500, 5400, -27, 70)]


class Glaciacion(unittest.TestCase):
    def test_nube_baja_sin_hielo_no_da_cota_pero_si_engelante(self):
        # CA-1 (ilustrativo, 11/12): Tw0 ~1800 m, isocero ~2000 m, tope de la nube a ~−6 °C
        d = perfil(1100, 4.0, 95, NUBE_BAJA, pr=0.8)
        self.assertEqual(d["glaciacion"]["estado"], "improbable")
        self.assertIsNone(d["cota_copo_m"])
        self.assertIsNone(d["cota_cuajado_m"])
        self.assertIsNone(d["cota_acum_m"])
        self.assertEqual(d["cota_estado"], "SIN_HIELO")
        self.assertIsNotNone(d["isocero_m"])               # isocero y Tw0 siguen visibles
        self.assertIsNotNone(d["tw0_m"])
        self.assertEqual(d["fase_cotas"]["1500"]["fase"], "lluvia")
        self.assertEqual(d["fase_cotas"]["2100"]["fase"], "lluvia_engelante")      # T < 0 °C bajo una nube sin hielo
        # Sin capa cálida por encima, el agua a T<0 es subenfriada por hipótesis (nube sin hielo): «posible», no «según el modelo».
        self.assertEqual(d["fase_cotas"]["2100"]["mecanismo"], "subenfriada_sin_hielo")
        self.assertFalse(d["riesgo_engelante"])
        self.assertEqual(d["riesgo_engelante_estado"], "posible")
        self.assertEqual(d["riesgo_engelante_mecanismo"], "subenfriada_sin_hielo")

    def test_frente_frio_profundo_conserva_la_cota_y_nieva(self):
        # CA-2: misma isocero pero nube profunda y fría → comportamiento heredado (Tw0 − 300 m)
        d = perfil(1000, 3.0, 90, FRENTE_FRIO, pr=1.5)
        self.assertEqual(d["glaciacion"]["estado"], "probable")
        self.assertEqual(d["cota_estado"], "OK")
        self.assertEqual(d["cota_copo_m"], round(d["tw0_m"] - 300))
        self.assertEqual(d["cota_acum_m"], round(d["tw0_m"] + 200))
        self.assertEqual({d["fase_cotas"][z]["fase"] for z in ("1800", "2100", "2400")}, {"nieve"})
        self.assertFalse(d["riesgo_engelante"])
        self.assertEqual(d["riesgo_engelante_estado"], "no_segun_modelo")

    def test_tope_entre_dos_niveles_es_dudosa_y_no_se_promedia(self):
        d = perfil(1100, 1.0, 95, [(850, 1450, -1, 95), (700, 2950, -8, 95), (600, 4150, -14, 95), (500, 5400, -23, 40)])
        self.assertEqual(d["glaciacion"]["estado"], "dudosa")
        self.assertEqual(d["cota_condicion"], "GLACIACION_DUDOSA")
        f = d["fase_cotas"]["2100"]
        self.assertEqual(f["fase"], "UNKNOWN")              # las dos hipótesis difieren: ni se elige ni se promedia
        self.assertEqual(f["candidatas"], ["lluvia_engelante", "nieve"])
        self.assertEqual(d["riesgo_engelante_estado"], "posible")
        self.assertFalse(d["riesgo_engelante"])             # «posible» no se presenta como hecho

    def test_sin_humedad_en_altura_la_glaciacion_es_unknown_y_no_hay_cota_inventada(self):
        # CA-3: HR ausente en los niveles de presión → ya no hay perfil: ni hielo ni cota se afirman
        d = perfil(1000, 3.0, 90, [(p, z, t, None) for p, z, t, _ in FRENTE_FRIO], pr=1.5)
        self.assertEqual(d["glaciacion"]["estado"], "UNKNOWN")
        self.assertIsNone(d["cota_copo_m"])
        self.assertNotEqual(d["cota_estado"], "SIN_HIELO")
        self.assertNotEqual(d["riesgo_engelante_estado"], "no_segun_modelo")

    def test_sin_niveles_altos_el_tope_no_se_acota_y_se_conserva_la_cota_heredada(self):
        # solo 850 y 700 hPa húmedos: el tope queda fuera de lo resuelto → UNKNOWN, y la cota de Tw0 sigue como antes
        d = perfil(1000, 3.0, 90, [(850, 1400, 0.5, 98), (700, 2900, -8, 95)], pr=1.5)
        self.assertEqual(d["glaciacion"]["estado"], "UNKNOWN")
        self.assertEqual(d["cota_condicion"], "GLACIACION_SIN_VERIFICAR")
        self.assertIsNotNone(d["cota_copo_m"])

    def test_umbral_de_la_cima_parametrico(self):
        # CA-9: el estado cambia con la T de la cima (nodo húmedo a 700 hPa, nodo seco a 600 hPa 1,5 °C más frío)
        casos = {-8.0: "improbable", -12.0: "dudosa", -16.0: "probable"}
        for t_cima, esperado in casos.items():
            with self.subTest(t_cima=t_cima):
                niv = [(850, 1450, t_cima + 6, 95), (700, 2950, t_cima, 95), (600, 4150, t_cima - 1.5, 40),
                       (500, 5400, t_cima - 9, 30)]
                d = perfil(1100, 2.0, 95, niv, pr=0.8)
                self.assertEqual(d["glaciacion"]["estado"], esperado)

    def test_precipitacion_intensa_degrada_improbable_a_dudosa(self):
        d = perfil(1100, 4.0, 95, NUBE_BAJA, pr=3.0)
        self.assertEqual(d["glaciacion"]["estado"], "dudosa")

    def test_no_hay_afirmacion_de_hecho_en_los_textos(self):
        d = perfil(1100, 4.0, 95, NUBE_BAJA, pr=0.8)
        self.assertNotIn("observad", str(d["glaciacion"]).lower())


class FaseYCotas(unittest.TestCase):
    def test_capa_calida_fina_sobre_fondo_helado_da_hielo_granulado_posible(self):
        d = perfil(1100, -4.0, 95, [(850, 1450, 1.5, 95), (700, 2950, -8, 95), (600, 4150, -16, 90), (500, 5400, -26, 60)])
        self.assertEqual(d["cota_estado"], "CAPA_CALIDA")
        self.assertEqual(d["fase_cotas"]["superficie"]["fase"], "hielo_granulado_posible")
        self.assertTrue(d["riesgo_engelante"])

    def test_tw0_censurado_en_la_superficie_no_fabrica_una_cota_bajo_el_terreno(self):
        d = perfil(1100, -3.0, 95, [(850, 1450, -5, 95), (700, 2950, -12, 95), (600, 4150, -20, 90), (500, 5400, -30, 40)])
        self.assertEqual(d["cota_estado"], "CENSURADA_SUPERFICIE")
        self.assertEqual(d["tw0_m"], 1100)
        self.assertGreaterEqual(d["cota_copo_m"], 1100)     # Tw0 − 300 m = 800 m habría quedado bajo el terreno
        self.assertGreaterEqual(d["cota_cuajado_m"], 1100)

    def test_sin_precipitacion_no_hay_fase_ni_riesgo(self):
        d = perfil(1100, 4.0, 95, NUBE_BAJA, pr=0.0)
        self.assertEqual(d["fase_cotas"]["2100"]["fase"], "sin_precipitacion")
        self.assertFalse(d["riesgo_engelante"])

    def test_precipitacion_ausente_es_unknown_no_cero(self):
        d = perfil(1100, 4.0, 95, NUBE_BAJA, pr=None)
        self.assertEqual(d["fase_cotas"]["2100"]["fase"], "UNKNOWN")
        self.assertNotEqual(d["riesgo_engelante_estado"], "no_segun_modelo")

    def test_cota_bajo_la_superficie_del_modelo_es_unknown(self):
        niv = FRENTE_FRIO
        d = perfil(2000, -2.0, 90, niv, pr=1.0)
        self.assertNotIn("1500", d["fase_cotas"])           # bajo la superficie del modelo: no se evalúa
        self.assertIn("superficie", d["fase_cotas"])


class Interacciones(unittest.TestCase):
    def test_foehn_efecto_seco_calido_y_viento(self):
        e = fa.foehn_efecto({}, tw_barlo=-6.0, tw_sota=-3.5, t_sota=1.0, v700_kmh=50)
        self.assertEqual(e["dTw_c"], 2.5)
        self.assertEqual(e["T_menos_Tw_sota_c"], 4.5)
        self.assertTrue(e["seco_calido"])
        self.assertTrue(e["favorable_nieve_producida"])
        self.assertTrue(e["viento_limita_produccion"])
        self.assertEqual(fa.foehn_efecto({}, -6.0, None, 1.0, 50)["estado"], "UNKNOWN")
        self.assertIsNone(fa.foehn_efecto({}, None, -3.0, 1.0, 50)["dTw_c"])      # sin barlovento: sin dTw, no 0

    def test_foehn_sobre_fondo_frio(self):
        hit = {"t": "x"}
        self.assertTrue(fa.foehn_fondo_frio(hit, 9, True, -6.0, 3.0, 0.8)["capa_calida_posible"])
        self.assertEqual(fa.foehn_fondo_frio(hit, 16, True, -6.0, 3.0, 0.8)["estado"], "NO_APLICA")
        self.assertEqual(fa.foehn_fondo_frio(hit, 9, False, -6.0, 3.0, 0.8)["estado"], "UNKNOWN")
        self.assertEqual(fa.foehn_fondo_frio(None, 9, True, -6.0, 3.0, 0.8)["estado"], "NO_APLICA")

    def test_adveccion_termica_solo_patron(self):
        self.assertEqual(fa.adveccion_termica(250, 60, 200, 50, 2)["estado"], "calida")
        self.assertEqual(fa.adveccion_termica(200, 60, 250, 50, -1)["estado"], "fria")
        self.assertEqual(fa.adveccion_termica(200, 60, 250, 50, 2)["estado"], "no_concluyente")
        self.assertEqual(fa.adveccion_termica(250, 10, 200, 10, 2)["estado"], "no_concluyente")
        self.assertEqual(fa.adveccion_termica(None, 60, 200, 50)["estado"], "UNKNOWN")

    def test_regimen_froude(self):
        self.assertEqual(fa.regimen_froude(0.3)["regimen"], "bloqueado")
        self.assertEqual(fa.regimen_froude(1.4)["regimen"], "sobre_cima")
        self.assertEqual(fa.regimen_froude(None)["regimen"], "UNKNOWN")


class Cableado(unittest.TestCase):
    def test_el_hit_de_foehn_lleva_su_efecto_sobre_la_fase_y_la_produccion(self):
        times = ["2026-11-10T06:00"]
        mk = lambda T, RH: {"temperature_2m": [T], "relative_humidity_2m": [RH]}      # noqa: E731
        pts = {"porte": {"time": times, "m": {"m": mk(-2.0, 95)}}, "puigcerda": {"time": times, "m": {"m": mk(8.0, 50)}}}
        pois = {"porte": {"alt_dem": 1600, "alt_ref": 1600}, "puigcerda": {"alt_dem": 1200, "alt_ref": 1200}}
        out = pi.foehn_diag(pts, pois, [{"t": times[0], "dir700": 350.0, "viento700_kmh": 60.0}])
        hit = next(f for f in out if f["barlovento"] == "porte")["primeras"][0]
        e = hit["efecto"]
        self.assertEqual(e["estado"], "OK")
        self.assertTrue(e["seco_calido"])                  # T − Tw ≥ 3 °C a sotavento
        self.assertFalse(e["favorable_nieve_producida"])   # Tw a sotavento > −2 °C
        self.assertTrue(e["viento_limita_produccion"])     # v700 ≥ 36 km/h
        self.assertIsNotNone(e["dTw_c"])

    def test_el_perfil_emite_evaporacion_regimen_y_adveccion(self):
        d = perfil(1100, 3.0, 40, [(850, 1450, 1, 45), (700, 2950, -6, 92), (600, 4150, -15, 92), (500, 5400, -24, 60)], pr=0.3)
        f = d["fase_cotas"]["1800"]
        self.assertIn("evap", f)
        self.assertIn(f["evap"]["estado"], ("OK", "UNKNOWN"))
        self.assertIn("regimen", d["regimen_froude"])
        self.assertIn("estado", d["adveccion"])



class TestRevision(unittest.TestCase):
    def test_nube_sin_hielo_sin_precipitacion_no_se_descarta(self):
        cap = {"estado": "OK", "tope_censurado": False, "t_tope_c": {"calida": -3.0, "fria": -4.0, "central": -3.5}}
        self.assertEqual(fa.glaciacion(cap, 0.0)["estado"], "dudosa")
        self.assertEqual(fa.glaciacion(cap, None)["estado"], "dudosa")
        self.assertEqual(fa.glaciacion(cap, 0.5)["estado"], "improbable")

    def test_glaciacion_unknown_evalua_ambas_hipotesis(self):
        nodes = [{"z": 1800.0, "T": 1.0, "RH": 90.0, "Tw": 0.5, "sfc": True, "p": 820},
                 {"z": 3000.0, "T": -8.0, "RH": 90.0, "Tw": -8.5, "sfc": False, "p": 700}]
        r = fa.fase_en_cota(nodes, 2400.0, 1.0, {"estado": "UNKNOWN"}, None)
        self.assertIn("fase_si_hielo", r)




class TestRegimenDiario(unittest.TestCase):
    def h(self, d, v=40.0, fr="sobre_cima", ad="neutra", pr=0.0, t="2026-12-12T12:00"):
        return {"t": t, "dir700": d, "viento700_kmh": v, "regimen_froude": {"regimen": fr}, "adveccion": {"estado": ad}, "pr_mm": pr}

    def test_sector_con_precipitacion_y_constancia(self):
        hs = [self.h(0, pr=0.0), self.h(0, pr=0.0), self.h(90, pr=1.0), self.h(90, pr=2.0)]
        r = fa.regimen_dia(hs)
        self.assertEqual((r["sector"], r["sector_calculado_con"], r["constancia"]), ("E", "con_precipitacion", 1.0))

    def test_sin_precipitacion_usa_todas_las_horas(self):
        r = fa.regimen_dia([self.h(270), self.h(270), self.h(270)])
        self.assertEqual((r["sector"], r["sector_calculado_con"]), ("W", "todas"))

    def test_direccion_cambiante_baja_la_constancia(self):
        r = fa.regimen_dia([self.h(0), self.h(180)])
        self.assertLess(r["constancia"], 0.2)

    def test_menos_de_la_mitad_de_datos_es_unknown(self):
        r = fa.regimen_dia([self.h(0), self.h(None), self.h(None)])
        self.assertEqual(r["estado"], "UNKNOWN")
        self.assertEqual(fa.regimen_dia([])["estado"], "UNKNOWN")

    def test_froude_mixto_no_se_promedia(self):
        r = fa.regimen_dia([self.h(0, fr="bloqueado"), self.h(0, fr="sobre_cima")])
        self.assertEqual(r["froude"], "mixto")
        self.assertEqual(r["froude_horas"], {"bloqueado": 1, "sobre_cima": 1})

    def test_froude_declara_la_capa_usada(self):
        a = dict(self.h(0), froude_capa_hpa=[850, 700]); b = dict(self.h(0), froude_capa_hpa=[700, 600])
        r = fa.regimen_dia([a, a])
        self.assertEqual((r["froude_capa_hpa"], r["froude_capa_horas"]), ("850-700", {"850-700": 2}))
        self.assertNotIn("Fr capa", r["etiqueta"])                       # la capa habitual no ensucia la etiqueta
        r = fa.regimen_dia([b, b])
        self.assertEqual(r["froude_capa_hpa"], "700-600")
        self.assertIn("Fr capa 700-600 hPa", r["etiqueta"])
        self.assertEqual(fa.regimen_dia([a, b])["froude_capa_hpa"], "mixta")
        self.assertIn("Fr capa mixta", fa.regimen_dia([a, b])["etiqueta"])   # capas distintas: no se disimula
        self.assertIsNone(fa.regimen_dia([self.h(0)])["froude_capa_hpa"])       # sin capa declarada: None, no inventada

    def test_froude_unknown_no_cuenta_como_estado(self):
        r = fa.regimen_dia([self.h(0, fr="UNKNOWN"), self.h(0, fr="UNKNOWN")])
        self.assertEqual(r["froude"], "UNKNOWN")

    def test_regimen_diario_agrupa_por_dia(self):
        r = fa.regimen_diario([self.h(0, t="2026-12-12T01:00"), self.h(90, t="2026-12-13T01:00")])
        self.assertEqual(sorted(r), ["2026-12-12", "2026-12-13"])
        self.assertEqual((r["2026-12-12"]["sector"], r["2026-12-13"]["sector"]), ("N", "E"))




class FroudePuntosAltos(unittest.TestCase):
    """Froude sin 850 hPa (punto alto): capa 700–600 hPa declarada, nunca inventada ni 0."""
    ALTO = [(850, 1450, 3.5, 90), (700, 2950, -6.2, 60), (600, 4150, -14, 40), (500, 5400, -23, 30)]

    def test_con_850_usa_850_700(self):
        d = perfil(1100, 4.0, 90, self.ALTO)
        self.assertEqual(d["froude_capa_hpa"], [850, 700])
        self.assertIsNotNone(d["froude"])

    def test_sin_850_sobre_el_terreno_usa_700_600(self):
        d = perfil(2282, -2.0, 90, self.ALTO)       # 850 hPa (1450 m) queda bajo la superficie del modelo
        self.assertEqual(d["froude_capa_hpa"], [700, 600])
        self.assertIsNotNone(d["froude"])
        self.assertIsInstance(d["regimen_froude"], dict)

    def test_solo_700_sin_capa_superior_es_unknown(self):
        d = perfil(1100, 4.0, 90, [self.ALTO[1]])          # solo 700 hPa: no hay pareja para N
        self.assertIsNone(d["froude"])
        self.assertIsNone(d["froude_capa_hpa"])

    def test_sin_700_sobre_el_terreno_es_unknown(self):
        d = perfil(3200, -8.0, 90, self.ALTO)              # 850 y 700 quedan bajo la superficie
        self.assertIsNone(d["froude"])
        self.assertIsNone(d["froude_capa_hpa"])

    def test_estabilidad_nula_no_da_froude_cero(self):
        iso = [(850, 1450, 0.0, 90), (700, 2950, -16.0, 60), (600, 4150, -25.0, 40)]   # θ decrece: N² ≤ 0
        d = perfil(1100, 4.0, 90, iso)
        self.assertIsNone(d["froude"])


if __name__ == "__main__":
    unittest.main()

