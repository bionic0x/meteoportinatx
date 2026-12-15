"""Relieve aplicado a las previsiones (F3, F3-C, ledgers): piezas puras, sin red."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import pirineo_carreteras as roads  # noqa: E402
import pirineo_orografia as oro  # noqa: E402
import relieve_prevision as rel  # noqa: E402


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / "scripts" / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


f3 = cargar("f3_prevision10d")
f3c = cargar("f3_carreteras")
ver = cargar("f3_verificar")
lr = cargar("ledger_remontes")
lc = cargar("ledger_carreteras")
cc = cargar("contraste_cubeta_capcir")
DOC = {"modelo": {"U_ref_ms": 14.0}, "cubeta": {"cpi_ref_das": 2.9, "dtmax_ref_c": 20.0}}
S = {"p_oro_mmh": [3.0] * 8 + [0.0] * 8, "abrigo_grados": [12.0] * 8 + [2.0] * 8, "barrera_m": [500.0] * 16}


class Factores(unittest.TestCase):
    def test_variantes_A_y_B(self):
        f = rel.factores(S, DOC, 0.0, 50.4)
        self.assertGreater(f["A"], 1.0)
        self.assertEqual(f["B"], f["A"])                      # barlovento: B = A
        f = rel.factores(S, DOC, 270.0, 50.4)
        self.assertEqual((f["A"], f["B"]), (1.0, rel.SOMBRA_FACTOR))   # sombra con flujo
        f = rel.factores(S, DOC, 270.0, 10.0)                  # sombra sin flujo (< 8 m/s): no se resta
        self.assertEqual(f["B"], f["A"])
        casi = dict(S, p_oro_mmh=[0.05] * 16)                  # forzamiento a mitad del umbral: B a mitad de camino
        f = rel.factores(casi, DOC, 0.0, 50.4)
        self.assertTrue(rel.SOMBRA_FACTOR < f["B"] < f["A"])
        self.assertFalse(f["en_tope"])
        self.assertTrue(rel.factores(dict(S, p_oro_mmh=[12.0] * 16), DOC, 0.0, 50.4)["en_tope"])

    def test_variante_C_relieve_residual(self):
        sres = dict(S, p_oro_residual_mmh=[1.0] * 8 + [0.0] * 8)
        f = rel.factores(sres, DOC, 0.0, 50.4)
        self.assertTrue(1.0 < f["C"] < f["A"])                 # menos realce: el modelo ya resuelve parte del relieve
        self.assertEqual(rel.factores(sres, DOC, 270.0, 50.4)["C"], rel.SOMBRA_FACTOR)   # sombra del forzamiento completo
        solo_residual_bajo = dict(S, p_oro_residual_mmh=[0.0] * 16)    # barlovento ya resuelto por el modelo
        self.assertEqual(rel.factores(solo_residual_bajo, DOC, 0.0, 50.4)["C"], 1.0)       # ni realce ni sombra
        self.assertIsNone(rel.factores(S, DOC, 0.0, 50.4)["C"])   # sin tabla residual: C UNKNOWN, no 1

    def test_barrera_con_el_nodo(self):
        s = {"barrera_nodos": {"42.75,1.5": 410, "42.5,1.5": 120}}
        self.assertTrue(rel.barrera_nodo(s, 42.75, 1.5)["nodo_tras_barrera"])
        self.assertFalse(rel.barrera_nodo(s, 42.5, 1.5)["nodo_tras_barrera"])
        self.assertEqual(rel.barrera_nodo(s, 42.25, 1.5)["estado"], "UNKNOWN")
        self.assertEqual(rel.barrera_nodo(None, 42.75, 1.5)["estado"], "UNKNOWN")

    def test_sin_viento_es_unknown(self):
        f = rel.factores(S, DOC, None, 40.0)
        self.assertEqual((f["estado"], f["A"], f["B"]), ("UNKNOWN", None, None))

    def test_abrigo_y_viento_efectivo(self):
        self.assertAlmostEqual(rel.viento_efectivo(S, 0.0, 100.0), 60.0)
        self.assertEqual(rel.viento_efectivo(S, 270.0, 100.0), 100.0)
        self.assertIsNone(rel.viento_efectivo({"p_oro_mmh": [1.0] * 16}, 0.0, 100.0))   # sin tabla: UNKNOWN

    def test_calibracion_exige_muestra(self):
        r = [{"abrigo_clase": "abrigado", "v700_kmh": 80.0, "cerrado_por_viento": False}] * 10
        self.assertEqual(rel.calibrar_k_abrigo(r)["abrigado"]["estado"], "INSUFICIENTE")
        r = ([{"abrigo_clase": "abrigado", "v700_kmh": 80.0, "cerrado_por_viento": False}] * 20
             + [{"abrigo_clase": "abrigado", "v700_kmh": 130.0, "cerrado_por_viento": True}] * 20)
        c = rel.calibrar_k_abrigo(r)["abrigado"]
        self.assertEqual(c["estado"], "AJUSTADO")
        self.assertEqual(c["acierto"], 1.0)
        self.assertTrue(60 / 130 <= c["k"] < 60 / 80)


class Columnas(unittest.TestCase):
    def test_columna_valida_y_vecinas(self):
        self.assertEqual(len(rel.celdas_vecinas(42.54, 1.73)), 4)
        self.assertIn((42.5, 1.75), rel.celdas_vecinas(42.54, 1.73))
        cs = [{"zs": 2101}, {"zs": 1250}, {"zs": 1827}]
        self.assertEqual(rel.columna_valida(cs, 1900)["zs"], 1827)
        self.assertIsNone(rel.columna_valida([{"zs": 2101}, {"zs": None}], 1400))

    def test_relleno_solo_cerca_de_la_superficie(self):
        serie = {"time": ["2026-12-23T08:00", "2026-12-23T09:00"], "temperature_2m": [-4.0, -4.0],
                 "relative_humidity_2m": [96.0, 96.0], "precipitation": [1.0, None]}
        r = rel.relleno_determinista(serie, 1700, 1760)
        self.assertEqual(r["estado"], "OK")
        self.assertEqual(r["dias"]["2026-12-23"]["horas"], 2)
        self.assertEqual(r["dias"]["2026-12-23"]["nieve_cm"], "UNKNOWN")      # una hora sin precipitación: no suma 0
        serie["precipitation"] = [1.0, 0.0]
        self.assertGreater(rel.relleno_determinista(serie, 1700, 1760)["dias"]["2026-12-23"]["nieve_cm"], 0)
        self.assertEqual(rel.relleno_determinista(serie, 1500, 1827)["estado"], "NO_APLICA")
        self.assertEqual(rel.relleno_determinista(serie, 1500, None)["estado"], "NO_APLICA")

    def test_cubeta_estados(self):
        self.assertEqual(rel.cubeta_punto({"cpi": 2.0, "cubeta_candidata": True}, DOC, -1.0, 0.0, 2.0)["estado"],
                         "EN_CONTRASTE")
        self.assertEqual(rel.cubeta_punto({"cpi": 2.0, "cuenca": True}, DOC, -1.0, 0.0, 2.0)["estado"], "OK")
        self.assertEqual(rel.cubeta_punto({"cpi": 2.0}, DOC, -1.0, 0.0, 2.0)["estado"], "NO_APLICA")
        self.assertEqual(rel.cubeta_punto({"cpi": 2.0, "cuenca": True}, DOC, None, 0.0, 2.0)["estado"], "UNKNOWN")
        sin = rel.cubeta_punto({"cpi": 2.9, "cuenca": True}, DOC, -1.0, 0.0, 2.0)
        con = rel.cubeta_punto({"cpi": 2.9, "cuenca": True}, DOC, -1.0, 0.0, 2.0, inversion_modelo_c=4.0)
        self.assertAlmostEqual(con["tmin_est"] - sin["tmin_est"], 4.0, places=1)   # la inversión del modelo no se cuenta dos veces
        self.assertEqual(rel.cubeta_punto({"cpi": 2.9, "cuenca": True}, DOC, -1.0, 0.0, 2.0,
                                          inversion_modelo_c=99.0)["tmin_est"], -1.0)

    def test_escarcha_por_saturacion_sobre_hielo(self):
        self.assertTrue(rel.escarcha_o_niebla(-6.0, -6.6))     # HR sobre agua ~95 %, saturado sobre hielo
        self.assertFalse(rel.escarcha_o_niebla(-6.0, -12.0))
        self.assertFalse(rel.escarcha_o_niebla(1.0, 1.0))
        self.assertIsNone(rel.escarcha_o_niebla(None, -3.0))


class TablasReales(unittest.TestCase):
    def test_cimas_tuneles_y_abrigo_de_carreteras(self):
        d = oro.load()
        self.assertIsNotNone(d)
        for cid in ("roc_calma", "roc_aude", "tossa_espiolets"):
            self.assertEqual(len(d["cimas"][cid]["abrigo_grados"]), 16)
        self.assertEqual(d["cima_de_estacion"]["est_font_romeu"], "roc_calma")
        envalira = max(d["carreteras"]["cg2"]["muestras"], key=lambda m: m["z"])
        self.assertLess(min(envalira["abrigo_grados"]), 4)          # el puerto queda expuesto a algún rumbo
        self.assertEqual(d["carreteras"]["cg2"]["tuneles"][0]["nombre"], "Túnel d'Envalira")
        self.assertTrue(d["puntos"]["est_les_angles"].get("cubeta_candidata"))
        self.assertFalse(d["puntos"]["est_masella"].get("cubeta_candidata", False))


class F3Relieve(unittest.TestCase):
    def test_variante_sin_factor_no_cuenta_como_cero(self):
        pm = [{"nieve": {"d": 10.0}, "nieve_A": {"d": 12.0}, "relieve_disponible": True, "lluvia": {}, "degh": {},
               "cub": {"d": [24, 24]}} for _ in range(3)]
        pm.append({"nieve": {"d": 10.0}, "relieve_disponible": True, "lluvia": {}, "degh": {}, "cub": {"d": [24, 24]}})
        diario, total = f3.resumen_cota(pm, ["d"], 4)
        self.assertEqual(total["nieve_10d_cm_relieve_A_p10_p50_p90"], [12.0, 12.0, 12.0])   # el miembro sin A sale fuera
        self.assertEqual(total["miembros_relieve_A"], 3)
        self.assertEqual(total["nieve_10d_cm_relieve_C_p10_p50_p90"], "UNKNOWN")           # ningún miembro con C

    def test_resumen_publica_variantes_aditivas(self):
        pm = [{"nieve": {"2026-12-21": 10.0}, "nieve_A": {"2026-12-21": 12.0}, "nieve_B": {"2026-12-21": 7.0},
               "lluvia": {}, "degh": {}, "cub": {"2026-12-21": [24, 24]}}]
        diario, total = f3.resumen_cota(pm, ["2026-12-21"], 1)
        self.assertEqual(diario["2026-12-21"]["nieve_cm_relieve_A_p10_p50_p90"], [12.0, 12.0, 12.0])
        self.assertEqual(total["nieve_10d_cm_relieve_B_p10_p50_p90"], [7.0, 7.0, 7.0])
        antiguo = [{"nieve": {}, "lluvia": {}, "degh": {}, "cub": {"2026-12-21": [24, 24]}}]
        self.assertNotIn("nieve_10d_cm_relieve_A_p10_p50_p90", f3.resumen_cota(antiguo, ["2026-12-21"], 1)[1])

    def test_cotas_de_estacion_y_puntos(self):
        self.assertEqual(f3.cotas_estacion({"base_m": 1640, "techo_m": 2360}), {"base": 1640, "media": 2000, "techo": 2360})
        self.assertEqual(f3.cotas_estacion({}), {})
        doc = oro.load()
        c = f3.coordenadas(doc)
        self.assertEqual(c["les-angles"][2]["nombre"], "Les Angles")
        self.assertEqual(f3.cima_de(doc, "est_les_angles")["nombre"], "Roc d'Aude (Les Angles)")
        self.assertIsNone(f3.cima_de(doc, "est_arcalis"))

    def test_contraste_arome(self):
        t = ["2026-12-15T10:00", "2026-12-15T11:00"]
        punto = {"hourly": {"time": t, "precipitation": [2.0, 1.0]}}
        nodo = {"hourly": {"time": t, "precipitation": [1.0, 1.0]}}
        cotas = {"2200": {"diario": {"2026-12-15": {"nieve_cm_p10_p50_p90": [0, 2.0, 4], "nieve_cm_relieve_C_p10_p50_p90": [0, 3.0, 5]}}}}
        r = f3.contraste_arome(punto, nodo, cotas, {"techo": 2200})["2026-12-15"]
        self.assertEqual((r["cociente_arome"], r["factor_C"]), (1.5, 1.5))
        seco = {"hourly": {"time": t, "precipitation": [0.2, 0.1]}}
        self.assertEqual(f3.contraste_arome(punto, seco, cotas, {"techo": 2200})["2026-12-15"]["cociente_arome"], "UNKNOWN")
        hueco = {"hourly": {"time": t, "precipitation": [1.0, None]}}
        self.assertIsNone(f3.contraste_arome(hueco, nodo, cotas, {"techo": 2200})["2026-12-15"]["precip_arome_punto_mm"])
        self.assertEqual(f3.contraste_arome(None, nodo, cotas, {}), "UNKNOWN")

    def test_viento_ausente_no_es_calma(self):
        t = ["2026-12-21T10:00", "2026-12-21T11:00", "2026-12-21T12:00"]
        v = f3.viento_diario(["2026-12-21"], t, [[None] * 3], [[None] * 3], 1, S, S)["2026-12-21"]
        self.assertEqual((v["p_cima_3h_ge60kmh"], v["miembros"]), ("UNKNOWN", 0))

    def test_viento_sin_cima_es_unknown(self):
        t = ["2026-12-21T10:00", "2026-12-21T11:00", "2026-12-21T12:00"]
        W, D = [[100.0] * 3], [[0.0] * 3]
        v = f3.viento_diario(["2026-12-21"], t, W, D, 1, None, S)["2026-12-21"]
        self.assertEqual(v["p_cima_3h_ge60kmh"], "UNKNOWN")
        self.assertEqual(v["p_base_3h_ge60kmh_con_abrigo"], 1.0)    # 100 × 0,6 = 60


class Carreteras(unittest.TestCase):
    def test_tw0_y_perfil(self):
        frio = [(1500, -5.0, -6.0), (3000, -15.0, -20.0)]
        self.assertEqual(f3c.altura_tw0(frio), float("-inf"))
        calido = [(1500, 10.0, 8.0), (3000, 6.0, 4.0)]
        self.assertEqual(f3c.altura_tw0(calido), float("inf"))
        mixto = [(1000, 5.0, 3.0), (1500, 1.0, 0.0), (3000, -10.0, -12.0)]
        self.assertTrue(1500 < f3c.altura_tw0(mixto) < 3000)
        self.assertEqual(f3c.t_en(mixto, 900), (None, None))       # bajo la superficie: sin perfil

    def test_resumen_km_unknown_y_tunel(self):
        road = {"muestras": [{"km": 0}, {"km": 1}, {"km": 2}, {"km": 3}],
                "tuneles": [{"km_puerto_evitado": [1, 3]}]}
        seg = f3c.tramos(road["muestras"])
        r = f3c.resumen_km(seg, [[False, False, True, True]], [False] * 4, road)
        self.assertEqual(r["p50_p90"], [2.0, 2.0])
        self.assertEqual(r["por_tunel_p50_p90"], [0.0, 0.0])        # todo el tramo nevado lo evita el túnel
        self.assertEqual(f3c.resumen_km(seg, [[True] * 4], [True] * 4, road)["p50_p90"], "UNKNOWN")
        casi = f3c.resumen_km(seg, [[False] * 4], [True, True, True, False], road)     # 3 de 3 km sin dato
        self.assertEqual((casi["p50_p90"], casi["p_algun_tramo"], casi["estado"]), ("UNKNOWN", "UNKNOWN", "PARCIAL"))
        falta = f3c.resumen_km(seg, [[False] * 4], [False] * 4, road, [[False, True, False, False]])
        self.assertEqual(falta["km_unknown"], 2.0)             # un extremo sin dato basta para que el tramo sea UNKNOWN

    def test_mobilitat_lector(self):
        raw = ('<table><tr><td><img/> Color de la neu Negra</td><td></td><td><h3>FASE NEGRA CG4- Accés al Port</h3>'
               '<p>- ES PROHIBEIX LA CIRCULACIÓ</p></td></tr><tr><td>Obres</td><td></td><td><h3>Obres CG2 Canillo</h3>'
               '<p>carril tallat</p></td></tr></table>').encode()
        items, meta = roads.parse_mobilitat(raw)
        self.assertEqual(meta["registros"], 2)
        self.assertEqual((items[0]["carretera"], items[0]["fase_neu"], items[0]["meteo"]), ("CG-4", "negra", True))
        self.assertEqual((items[1]["carretera"], items[1]["meteo"]), ("CG-2", False))
        with self.assertRaises(roads.FormatoDesconocido):
            roads.parse_mobilitat(b"<html><body>Manteniment</body></html>")
        verde = (b'<table><tr><td>Color de la neu Verd</td><td></td><td><h3>FASE VERDA CG2</h3><p>Circulaci\xc3\xb3 normal</p>'
                 b'</td></tr></table>')
        self.assertFalse(roads.parse_mobilitat(verde)[0][0]["meteo"])   # fase verd: circulación normal
        st = roads.estado_oficial(lambda url: b"<html></html>")
        self.assertEqual(st["fuentes"]["mobilitat"]["estado"], "UNKNOWN")

    def test_ledger_carreteras_contingencia(self):
        rd = {"cg2": {"muestras": [{"lat": 42.54, "lon": 1.72}]}, "c16": {"muestras": [{"lat": 42.3, "lon": 1.85}]}}
        dia = {"nieve": {"p_algun_tramo": 0.8}, "ventisca": {"p_algun_tramo": 0.0}, "rehielo": {"p_algun_tramo": 0.0}}
        seco = {"nieve": {"p_algun_tramo": 0.1}, "ventisca": {"p_algun_tramo": 0.0}, "rehielo": {"p_algun_tramo": 0.2}}
        em = [{"emitido_utc": "2026-12-20T00:00+00:00", "carreteras": {"cg2": {"diario": {"2026-12-21": dia}},
                                                                     "c16": {"diario": {"2026-12-21": seco}}}}]
        ln = [{"capturado_utc": "2026-12-21T08:00+00:00", "fuente": "mobilitat", "estado": "OK",
               "incidencias_meteo": [{"carretera": "CG-2"}]},
              {"capturado_utc": "2026-12-21T08:00+00:00", "fuente": "sct", "estado": "UNKNOWN", "incidencias_meteo": None}]
        r = lc.comparar(ln, em, rd)
        self.assertEqual(r["tabla"]["aciertos"], 1)
        self.assertEqual(sum(r["tabla"].values()), 1)              # la C-16 no cuenta: su fuente no se leyó


class Ledgers(unittest.TestCase):
    def test_cierre_por_viento_solo_si_el_parte_lo_dice(self):
        self.assertTrue(lr.es_cierre_por_viento("no", "Fermé : vent"))
        self.assertFalse(lr.es_cierre_por_viento("no", "maintenance"))
        self.assertFalse(lr.es_cierre_por_viento("sí", ""))
        self.assertIsNone(lr.es_cierre_por_viento("", "vent"))

    def test_verificar_insuficiente_y_crps(self):
        prev = {"estaciones": {"x": {"cotas": {"2000": {"diario": {
            "2026-12-21": {"nieve_cm_p10_p50_p90": [1.0, 2.0, 3.0], "nieve_cm_relieve_A_p10_p50_p90": [1.0, 3.0, 5.0],
                           "nieve_cm_relieve_B_p10_p50_p90": [0.0, 2.0, 4.0]}}}}}}}
        obs = [{"estacion": "x", "cota_m": "2000", "desde": "2026-12-21", "hasta": "2026-12-21", "nieve_nueva_cm": "2"}]
        r = ver.verificar(prev, obs)
        self.assertEqual(r["veredicto"]["estado"], "INSUFICIENTE")
        self.assertEqual(r["filas"][0]["metodo"], "total_por_miembro")
        prev["estaciones"]["x"]["cotas"]["2000"]["nieve_10d_cm_p10_p50_p90"] = [0.5, 2.5, 9.0]
        self.assertEqual(ver.verificar(prev, obs)["filas"][0]["bruto"], [0.5, 2.5, 9.0])   # total, no suma de cuantiles
        self.assertEqual(r["metricas"]["bruto"]["mae"], 0.0)
        self.assertAlmostEqual(ver.crps_tres([2.0, 2.0, 2.0], 2.0), 0.0)
        sin_dato = [{**obs[0], "nieve_nueva_cm": ""}]
        self.assertEqual(ver.verificar(prev, sin_dato)["metricas"]["bruto"]["n"], 0)

    def test_contraste_cubeta_sin_futuro(self):
        prevs = [{"emitido_utc": "2026-12-22T00:00+00:00", "estaciones": {"les-angles": {"cubeta_base": {
            "2026-12-21": {"tmin_cubeta_p50_p10": [-9.0, -12.0], "tmin_modelo_p50": -4.0}}}}}]
        obs = [{"noche": "2026-12-21", "estacion": "les-angles", "tmin_obs_c": "-10"}]
        self.assertEqual(cc.contrastar(obs, prevs)["estaciones"], {})          # emisión posterior a la noche: fuera
        prevs[0]["emitido_utc"] = "2026-12-21T18:00+00:00"                     # ya empezada la noche: fuera
        self.assertEqual(cc.contrastar(obs, prevs)["estaciones"], {})
        prevs[0]["emitido_utc"] = "2026-12-21T00:00+00:00"
        s = cc.contrastar(obs, prevs)["estaciones"]["les-angles"]
        self.assertEqual((s["mae_cubeta"], s["mae_modelo"], s["propuesta"]), (1.0, 6.0, "SIN_DECISION"))


if __name__ == "__main__":
    unittest.main()
