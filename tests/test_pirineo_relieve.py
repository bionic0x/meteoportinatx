"""Pirineo · relieve fino (cota efectiva, cubeta fría) y carreteras: contratos y ausencia de dato = UNKNOWN."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pirineo  # noqa: E402
import pirineo_carreteras as roads  # noqa: E402
import pirineo_orografia as oro  # noqa: E402

NOW = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)


def doc_stub(cpi=3.0, p=2.0, w=1.0):
    pt = {"nombre": "X", "p_oro_mmh": [p] * 16, "ascenso_ms": [w] * 16, "cpi": cpi, "tpi_m": -100, "cubeta_calibrable": True,
          "fuente": "pirineo.POIS", "tipo": "pueblo"}
    return {"schema": 1, "generado": "2026-11-25T00:00:00Z", "fuente_dem": "stub",
            "modelo": {"nombre": "stub", "U_ref_ms": 14.0, "direcciones": [i * 22.5 for i in range(16)]},
            "cubeta": {"cpi_ref_das": 3.0, "dtmax_ref_c": 20.0},
            "puntos": {"das": dict(pt), "masella": {**pt, "cpi": 0.5}},
            "carreteras": {"c16": {"nombre": "C-16", "pais": "CAT", "etiquetas": [[0, "Das"], [1, "Puigcerdà"]],
                                   "muestras": [{"lat": 42.38, "lon": 1.866, "km": 0, "z": 1100, "cpi": 3.0, "cuenca": True},
                                                {"lat": 42.43, "lon": 1.928, "km": 7, "z": 1150, "cpi": 3.0, "cuenca": True}]}},
            "puertos": {}}


def profile(hours=24, pr=2.0, cota=1500, wind=50.0, d=135.0):
    return [{"t": (NOW + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M"), "cota_copo_m": cota, "pr_mm": pr,
             "viento700_kmh": wind, "dir700": d, "flujo": "SE"} for h in range(hours)]


def series(tmin=-4.0, cloud=0.0):
    tt = [(NOW + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(-2, 26)]
    T = [tmin + abs(h - 3) * 0.5 for h in range(len(tt))]
    return {"time": tt, "m": {"ecmwf_ifs": {"temperature_2m": T, "cloud_cover": [cloud] * len(tt)}}}


POIS = [{"id": "das", "lat": 42.38, "lon": 1.866, "zona": "Cerdanya"},
        {"id": "masella", "lat": 42.356, "lon": 1.908, "zona": "Cerdanya"}]


class Orografia(unittest.TestCase):
    def test_precipitacion_baja_la_cota_y_sin_lluvia_no(self):
        f = oro.forzamiento(doc_stub()["puntos"]["das"], doc_stub(), 135, 14.0)   # p_oro 2 → realce 1,33
        self.assertEqual(oro.cota_efectiva(1500, 3.0, f)["fusion_m"], round(100 * (3.0 * 1.33) ** 0.7))
        self.assertEqual(oro.cota_efectiva(1500, 0.0, f)["cota_copo_efectiva_m"], 1500)

    def test_precipitacion_desconocida_es_parcial_no_cero(self):
        f = oro.forzamiento(doc_stub()["puntos"]["das"], doc_stub(), 135, 14.0)
        c = oro.cota_efectiva(1500, None, f)
        self.assertEqual(c["estado"], "PARCIAL")
        self.assertIsNone(c["fusion_m"])

    def test_realce_es_factor_sin_unidades(self):
        d = doc_stub(p=6.0)
        f = oro.forzamiento(d["puntos"]["das"], d, 135, 14.0)
        self.assertEqual(f["realce"], 2.0)                       # tope
        self.assertEqual(oro.cota_efectiva(1500, 0.0, f)["fusion_m"], 0)   # sin lluvia del perfil, el relieve no funde

    def test_fusion_no_baja_del_suelo(self):
        f = oro.forzamiento(doc_stub()["puntos"]["das"], doc_stub(), 135, 14.0)
        self.assertEqual(oro.cota_efectiva(1500, 5.0, f, capa_m=120)["fusion_m"], 120)

    def test_sin_precipitacion_en_24h_no_es_unknown(self):
        with patch.object(oro, "load", return_value=doc_stub()):
            r = pirineo.relieve_diag(POIS, {"sur": profile(pr=0.0)}, None, now=NOW)
        das = r["orografia"]["puntos"]["das"]
        self.assertEqual(das["estado"], "OK")
        self.assertTrue(das["sin_precipitacion_24h"])
        c16 = r["exposicion"]["carreteras"]["c16"]
        self.assertEqual((c16["km_sin_precipitacion"], c16["km_unknown"], c16["km_sobre_cota"]), (7.0, 0.0, 0.0))

    def test_relieve_diag_minimo_24h_y_unknown_sin_perfil(self):
        with patch.object(oro, "load", return_value=doc_stub()):
            r = pirineo.relieve_diag(POIS, {"sur": profile()}, None, now=NOW)
            das = r["orografia"]["puntos"]["das"]
            self.assertEqual(das["estado"], "OK")
            self.assertLess(das["min24"]["cota_copo_efectiva_m"], 1500)
            r = pirineo.relieve_diag(POIS, {}, None, now=NOW)
            self.assertEqual(r["orografia"]["puntos"]["das"]["estado"], "UNKNOWN")
            self.assertIsNone(r["exposicion"]["carreteras"]["c16"]["km_sobre_cota"])

    def test_precipitacion_desconocida_no_da_exposicion_cero(self):
        with patch.object(oro, "load", return_value=doc_stub()):
            r = pirineo.relieve_diag(POIS, {"sur": profile(pr=None)}, None, now=NOW)
        self.assertEqual(r["orografia"]["puntos"]["das"]["estado"], "PARCIAL")
        self.assertIsNone(r["orografia"]["puntos"]["das"]["min24"])
        c16 = r["exposicion"]["carreteras"]["c16"]
        self.assertIsNone(c16["km_sobre_cota"])
        self.assertEqual(c16["km_unknown"], 7.0)

    def test_estado_global_no_es_ok_si_todo_es_unknown(self):
        with patch.object(oro, "load", return_value=doc_stub()):
            r = pirineo.relieve_diag(POIS, {}, None, now=NOW)
        self.assertEqual(r["orografia"]["estado"], "UNKNOWN")

    def test_divisoria_toma_la_cota_mas_baja(self):
        d = doc_stub(p=0.0, w=0.0)
        prof = {"norte": profile(pr=0.5, cota=1400), "sur": profile(pr=0.5, cota=1700)}
        r = oro.diag_punto(d["puntos"]["das"], d, prof, ["norte", "sur"], NOW)
        self.assertEqual(r["min24"]["cota_copo_efectiva_m"], 1400 - round(100 * 0.5 ** 0.7))
        self.assertEqual(r["min24"]["perfil"], "norte")

    def test_tabla_incompleta_no_carga(self):
        import json
        import tempfile
        d = doc_stub()
        d["puntos"]["das"]["p_oro_mmh"] = [1.0] * 15
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(d, f)
        self.assertIsNone(oro.load(Path(f.name)))
        Path(f.name).unlink()

    def test_mauri_y_llaret_tienen_la_misma_ficha_que_el_resto(self):
        pts = oro.load()["puntos"]
        for pid, alt in (("mauri", 2412), ("llaret", 2376)):
            p = pts[pid]
            self.assertEqual((p["zona"], p["tipo"], p["alt_ref"], p["fuente"]), ("Capcir", "cima", alt, "pirineo.POIS"))
            self.assertEqual(len(p["p_oro_mmh"]), 16)
            self.assertEqual(len(p["ascenso_ms"]), 16)
            self.assertIn("SUPUESTO", p["nota_relieve"])
            self.assertEqual(pirineo.vertiente({"id": pid, "zona": p["zona"]}), "norte")

    def test_puntos_del_json_cubren_pois_y_extras_tienen_vertiente(self):
        pts = oro.load()["puntos"]
        self.assertTrue({p[0] for p in pirineo.POIS} - set(pirineo.POIS_SIN_RELIEVE) <= set(pts))   # excepción acotada en test_cada_poi_tiene_su_propia_ficha_en_la_tabla
        extras = {k: v for k, v in pts.items() if v.get("fuente") != "pirineo.POIS"}
        self.assertGreater(len(extras), 60)
        for k, v in extras.items():
            self.assertIn(v.get("vertiente"), ("norte", "sur", "divisoria"), k)
            self.assertIn(v.get("tipo"), ("cima", "collado", "pueblo", "estacion_esqui"), k)
        self.assertEqual(pts["ax"]["zona"], "Ariège")
        for k, v in pts.items():
            if v["tipo"] == "estacion_esqui":
                self.assertLess(v["base_m"], v["techo_m"], k)

    def test_cada_poi_tiene_su_propia_ficha_en_la_tabla(self):
        # Un id de POIS que coincida con un punto extra (p. ej. el pueblo «puyvalador») heredaría una ficha ajena.
        doc = oro.load()
        pts, dom = doc["puntos"], doc["dominio"]
        for pid, name, la, lo, kind, zone, ref in pirineo.POIS:
            with self.subTest(poi=pid):
                if pid in pirineo.POIS_SIN_RELIEVE:
                    self.assertNotIn(pid, pts)
                    # fuera del dominio de la tabla o a menos de 0,1° de su borde oeste: no se extrapola
                    self.assertLess(lo, dom["lon_w"] + 0.1)
                    continue
                p = pts[pid]
                self.assertEqual((p["fuente"], p["tipo"], p["zona"], p["alt_ref"]), ("pirineo.POIS", kind, zone, ref))
                self.assertEqual((p["lat"], p["lon"]), (la, lo))

    def test_areas_de_esqui_tienen_punto_del_motor_dentro_del_recuadro(self):
        import re
        html = (Path(__file__).resolve().parents[1] / "src" / "pirineo_app.html").read_text(encoding="utf-8")
        body = re.search(r"const ORO_POI = \{(.*?)\};", html, re.S).group(1)
        oro_poi = {k: (None if v == "null" else v.strip('"')) for k, v in re.findall(r'(est_\w+):("[\w]+"|null)', body)}
        pts, box = oro.load()["puntos"], pirineo.BOX
        ids = {p[0]: p for p in pirineo.POIS}
        est = {k: v for k, v in pts.items() if v["tipo"] == "estacion_esqui"}
        self.assertFalse(set(est) & set(pirineo.ESQUI_SIN_RELIEVE))
        self.assertEqual(set(oro_poi), set(est) | set(pirineo.ESQUI_SIN_RELIEVE))
        for k, pid in oro_poi.items():
            with self.subTest(area=k):
                self.assertIn(pid, ids)                     # ninguna área queda «sin punto»
                la, lo = ids[pid][2], ids[pid][3]
                self.assertTrue(box["lat_s"] <= la <= box["lat_n"] and box["lon_w"] <= lo <= box["lon_e"])
        nuevas = {"est_puyvalador": "puyvalador_esqui", "est_pal_arinsal": "pal_arinsal", "est_ax3d": "ax3d_esqui",
                  "est_ascou": "ascou_esqui", "est_mijanes": "mijanes_esqui", "est_camurac": "camurac_esqui",
                  "est_baqueira": "baqueira", "est_cerler": "cerler", "est_boi_taull": "boi_taull", "est_espot": "espot",
                  "est_port_aine": "port_aine", "est_tavascan": "tavascan"}
        for area, pid in nuevas.items():
            with self.subTest(area=area):
                self.assertEqual(oro_poi[area], pid)
                self.assertEqual((ids[pid][2], ids[pid][3]), (est[area]["lat"], est[area]["lon"]))
                self.assertEqual(ids[pid][6], est[area]["base_m"])
                self.assertEqual(pirineo.vertiente({"id": pid, "zona": ids[pid][5]}), est[area]["vertiente"])
        nuevos = set(nuevas.values()) | {v[0] for v in pirineo.ESQUI_SIN_RELIEVE.values()}
        self.assertFalse(nuevos & set(pirineo.CORTE))      # el corte Andorra–Cerdanya no cambia
        self.assertFalse(nuevos & {x for pair in pirineo.FOEHN_PAIRS for x in pair[:2]})
        for area, (pid, base, top, _) in pirineo.ESQUI_SIN_RELIEVE.items():
            with self.subTest(area=area):
                self.assertEqual(oro_poi[area], pid)
                self.assertIn(pid, pirineo.POIS_SIN_RELIEVE)
                self.assertEqual(ids[pid][6], base)
                self.assertLess(base, top)

    def test_areas_sin_ficha_salen_con_relieve_unknown(self):
        # Mecanismo vigente aunque hoy no haya ninguna: un área sin ficha no inventa una cota efectiva.
        pois = [{"id": "x_sin", "nombre": "Prueba", "lat": 42.6, "lon": 0.3, "zona": "Ribagorza", "tipo": "estacion"}]
        with patch.object(pirineo, "ESQUI_SIN_RELIEVE", {"est_x_sin": ("x_sin", 1500, 2500, "prueba")}):
            r = pirineo.relieve_diag(pois, {"sur": [], "norte": []}, None, NOW)
        row = r["orografia"]["estaciones_esqui"]["estaciones"]["est_x_sin"]
        self.assertEqual((row["estado"], row["cota_copo_efectiva_m"], row["fraccion_sobre_cota"]), ("UNKNOWN", None, None))
        self.assertEqual((row["base_m"], row["techo_m"]), (1500, 2500))
        self.assertIn("relieve", row["motivo"])
        self.assertNotIn("x_sin", r["orografia"]["puntos"])

    def test_fichas_del_oeste_marcadas_y_completas(self):
        doc = oro.load()
        pts, ref = doc["puntos"], doc["puntos"]["masella"]
        for pid in pirineo.POIS_RELIEVE_OESTE:
            for k in (pid, "est_" + pid):
                with self.subTest(ficha=k):
                    f = pts[k]
                    self.assertEqual(f.get("dominio_relieve"), "oeste")
                    for campo in ("p_oro_mmh", "ascenso_ms", "p_oro_residual_mmh", "abrigo_grados", "barrera_m"):
                        self.assertEqual(len(f[campo]), 16, campo)
                    self.assertTrue(f["barrera_nodos"])
                    self.assertGreater(f["lon"], -0.6 + 0.9)       # ≥0,9° (~75 km) del borde oeste del dominio
        oeste = {k for k, v in pts.items() if v.get("dominio_relieve") == "oeste"}
        self.assertEqual(oeste, set(pirineo.POIS_RELIEVE_OESTE) | {"est_" + p for p in pirineo.POIS_RELIEVE_OESTE})
        self.assertEqual(sorted(doc["relieve_oeste"]["puntos"]), sorted(oeste))
        self.assertGreaterEqual(doc["relieve_oeste"]["control"]["p_oro_solape"]["correlacion_mediana"], 0.98)
        self.assertNotIn("dominio_relieve", ref)

    def test_relieve_del_oeste_usa_su_perfil_y_nunca_el_oriental(self):
        pois = [{"id": "cerler", "nombre": "Cerler", "lat": 42.587, "lon": 0.5403, "zona": "Ribagorza", "tipo": "estacion"}]
        sin = pirineo.relieve_diag(pois, {"sur": profile(), "norte": profile()}, None, NOW)
        self.assertEqual(sin["orografia"]["puntos"]["cerler"]["estado"], "UNKNOWN")
        self.assertEqual(sin["orografia"]["estaciones_esqui"]["estaciones"]["est_cerler"]["estado"], "UNKNOWN")
        con = pirineo.relieve_diag(pois, {"sur": [], "norte": [], "pallars": profile()}, None, NOW)
        self.assertEqual(con["orografia"]["puntos"]["cerler"]["estado"], "OK")
        row = con["orografia"]["estaciones_esqui"]["estaciones"]["est_cerler"]
        self.assertEqual((row["base_m"], row["techo_m"]), (1504, 2636))
        self.assertIsNotNone(row["cota_copo_efectiva_m"])

    def test_dominio_incluye_el_ariege(self):
        d = oro.load()
        self.assertGreaterEqual(d["dominio"]["lat_n"], 43.0)
        self.assertTrue({"rn20_ariege", "rn20_puymorens", "d613_pailheres", "d618"} <= set(d["carreteras"]))

    def test_puntos_extra_se_diagnostican_sin_pois(self):
        d = doc_stub()
        d["puntos"]["ax"] = {**d["puntos"]["das"], "nombre": "Ax", "tipo": "pueblo", "zona": "Ariège", "vertiente": "norte",
                             "lat": 42.72, "lon": 1.84, "fuente": "geocodificador"}
        with patch.object(oro, "load", return_value=d):
            r = pirineo.relieve_diag([], {"norte": profile(), "sur": profile()}, None, now=NOW)
        self.assertIn("ax", r["orografia"]["puntos"])
        self.assertNotIn("das", r["orografia"]["puntos"])          # punto de POIS sin resolver: se omite como antes
        self.assertEqual(r["orografia"]["puntos"]["ax"]["estado"], "OK")

    def test_divisoria_no_tapa_un_lado_sin_dato(self):
        d = doc_stub(p=0.0)
        prof = {"norte": profile(pr=0.0, cota=1700), "sur": profile(pr=None, cota=1400)}
        r = oro.diag_punto(d["puntos"]["das"], d, prof, ["norte", "sur"], NOW, n_esperado=2)
        self.assertEqual(r["estado"], "PARCIAL")
        self.assertFalse(r["sin_precipitacion_24h"])

    def test_divisoria_con_un_solo_perfil_es_parcial(self):
        d = doc_stub(p=0.0)
        r = oro.diag_punto(d["puntos"]["das"], d, {"norte": profile(pr=1.0)}, ["norte"], NOW, n_esperado=2)
        self.assertEqual(r["estado"], "PARCIAL")
        self.assertIn("motivo", r)

    def test_estado_global_parcial_si_falta_algun_punto(self):
        d = doc_stub()
        d["puntos"]["ax"] = {**d["puntos"]["das"], "tipo": "pueblo", "zona": "Ariège", "vertiente": "norte",
                             "lat": 42.72, "lon": 1.84, "fuente": "geocodificador"}
        with patch.object(oro, "load", return_value=d):
            r = pirineo.relieve_diag(POIS, {"sur": profile()}, None, now=NOW)     # sin perfil norte: Ax UNKNOWN
        self.assertEqual(r["orografia"]["puntos"]["ax"]["estado"], "UNKNOWN")
        self.assertEqual(r["orografia"]["estado"], "PARCIAL")

    def test_cimas_no_dan_cota_a_las_carreteras(self):
        d = doc_stub()
        d["puntos"]["das"]["tipo"] = "cima"
        d["puntos"]["masella"]["tipo"] = "estacion_esqui"
        with patch.object(oro, "load", return_value=d):
            r = pirineo.relieve_diag(POIS, {"sur": profile(pr=0.0)}, None, now=NOW)
        self.assertEqual(r["exposicion"]["carreteras"]["c16"]["km_unknown"], 7.0)

    def test_meseta_de_font_romeu_es_divisoria(self):
        pts = oro.load()["puntos"]
        for k in ("font_romeu", "bolquere", "odeillo", "eyne", "est_font_romeu", "est_pyrenees2000"):
            self.assertEqual(pts[k].get("vertiente"), "divisoria", k)
        self.assertNotIn("vertiente", pts["puigcerda"])           # el fondo catalán sigue con el mapa del motor

    def test_vertiente_de_la_tabla_manda_sobre_la_del_motor(self):
        # 26-11-2026: fondo catalán seco de noche y nieve en la meseta francesa con N–NW
        d = doc_stub(p=0.0)
        d["puntos"]["das"]["vertiente"] = "divisoria"
        prof = {"norte": profile(pr=1.0, cota=1400), "sur": profile(pr=0.0, cota=1700)}
        with patch.object(oro, "load", return_value=d):
            r = pirineo.relieve_diag(POIS, prof, None, now=NOW)
        das = r["orografia"]["puntos"]["das"]
        self.assertEqual(das["vertiente"], "divisoria")
        self.assertFalse(das["sin_precipitacion_24h"])
        self.assertEqual(das["min24"]["perfil"], "norte")

    def test_estacion_esqui_fraccion_sobre_cota(self):
        s = {"base_m": 1500, "techo_m": 2500}
        ok = {"estado": "OK", "min24": {"cota_copo_efectiva_m": 2000}}
        self.assertEqual(oro.estacion_esqui(s, ok)["fraccion_sobre_cota"], 0.5)
        self.assertEqual(oro.estacion_esqui(s, {"estado": "OK", "min24": {"cota_copo_efectiva_m": 1200}})["fraccion_sobre_cota"], 1.0)
        self.assertIsNone(oro.estacion_esqui(s, {"estado": "PARCIAL", "min24": None})["fraccion_sobre_cota"])
        seco = oro.estacion_esqui(s, {"estado": "OK", "sin_precipitacion_24h": True, "min24": None})
        self.assertTrue(seco["sin_precipitacion_24h"])
        self.assertIsNone(seco["fraccion_sobre_cota"])

    def test_sin_tablas_todo_unknown(self):
        with patch.object(oro, "load", return_value=None):
            r = pirineo.relieve_diag(POIS, {"sur": profile()}, None, now=NOW)
        self.assertTrue(all(v["estado"] == "UNKNOWN" for v in r.values()))


class Cubeta(unittest.TestCase):
    def test_noche_despejada_y_calma_enfria_la_cubeta(self):
        d = doc_stub()
        c = oro.cubeta_punto(d["puntos"]["das"], d, series(-4.0, 0.0), profile(wind=10.0), NOW)
        m = c["modelos"]["ecmwf_ifs"]
        self.assertEqual(m["estado"], "OK")
        self.assertAlmostEqual(m["tmin_est"], -4.0 - 0.6 * 20.0, places=1)

    def test_cielo_cubierto_no_cambia_la_minima(self):
        d = doc_stub()
        m = oro.cubeta_punto(d["puntos"]["das"], d, series(-4.0, 100.0), profile(wind=10.0), NOW)["modelos"]["ecmwf_ifs"]
        self.assertEqual(m["tmin_est"], -4.0)

    def test_sin_viento_de_700_es_unknown(self):
        d = doc_stub()
        m = oro.cubeta_punto(d["puntos"]["das"], d, series(), [], NOW)["modelos"]["ecmwf_ifs"]
        self.assertEqual(m["estado"], "UNKNOWN")

    def test_punto_que_no_es_cubeta(self):
        d = doc_stub()
        self.assertEqual(oro.cubeta_punto(d["puntos"]["masella"], d, series(), profile(), NOW)["estado"], "NO_APLICA")

    def test_valle_estrecho_no_calibrado(self):
        d = doc_stub()
        pt = {**d["puntos"]["das"], "cubeta_calibrable": False}
        self.assertEqual(oro.cubeta_punto(pt, d, series(), profile(), NOW)["estado"], "NO_CALIBRADO")

    def test_rampa_de_calma(self):
        self.assertAlmostEqual(oro.factor_noche(0, 10.0), 0.5)
        self.assertEqual(oro.factor_noche(50, 6.0), 0.5)

    def test_andorra_se_publica_como_no_calibrado(self):
        d = doc_stub()
        d["puntos"]["escaldes"] = {**d["puntos"]["das"], "cubeta_calibrable": False}
        pois = POIS + [{"id": "escaldes", "lat": 42.509, "lon": 1.539, "zona": "Andorra"}]
        with patch.object(oro, "load", return_value=d):
            r = pirineo.relieve_diag(pois, {"sur": profile()}, {"escaldes": series(), "das": series()}, now=NOW)
        self.assertEqual(r["cubeta_fria"]["puntos"]["escaldes"]["estado"], "NO_CALIBRADO")

    def test_abrigo_por_sector_en_el_diagnostico_del_punto(self):
        doc = doc_stub()
        doc["puntos"]["das"]["abrigo_grados"] = [12.0] * 16
        doc["puntos"]["das"]["barrera_m"] = [800.0] * 16
        with patch.object(oro, "load", return_value=doc):
            r = pirineo.relieve_diag(POIS, {"sur": profile(d=270.0)}, None, now=NOW)
        das, mas = r["orografia"]["puntos"]["das"]["abrigo"], r["orografia"]["puntos"]["masella"]["abrigo"]
        self.assertEqual((das["estado"], das["abrigo_clase"], das["barrera_m"]), ("OK", "abrigado", 800))
        self.assertIn("no velocidad del viento", das["texto"])
        self.assertEqual((mas["estado"], mas["abrigo_clase"], mas["abrigo_grados"]), ("UNKNOWN", None, None))   # sin tabla: UNKNOWN, no 0

    def test_abrigo_sin_direccion_es_unknown_y_interpola_en_circulo(self):
        s = {"abrigo_grados": [0.0] * 15 + [16.0], "barrera_m": [0.0] * 15 + [100.0]}
        self.assertEqual(oro.abrigo_sector(s, None)["estado"], "UNKNOWN")
        self.assertEqual(oro.abrigo_sector(s, 348.75)["abrigo_grados"], 8.0)      # entre 337,5° y 0°
        self.assertEqual(oro.abrigo_sector(s, 337.5)["abrigo_clase"], "abrigado")

    def test_tablas_reales_llevan_abrigo_en_el_capcir_y_alrededores(self):
        doc = oro.load()
        for pid in ("les_angles", "matemale", "formigueres", "font_romeu", "das", "masella", "andorra_vella"):
            a = doc["puntos"][pid]["abrigo_grados"]
            self.assertEqual(len(a), 16)
            self.assertTrue(all(isinstance(x, float) and x >= 0 for x in a), pid)
        for pid in ("mauri", "llaret"):                                          # sin dato en GEO-01: UNKNOWN, no ceros
            self.assertNotIn("abrigo_grados", doc["puntos"][pid])
            self.assertEqual(oro.abrigo_sector(doc["puntos"][pid], 270.0)["estado"], "UNKNOWN")

    def test_tablas_reales_son_reproducibles_desde_el_csv(self):
        import csv
        csv_path = Path(__file__).resolve().parents[1] / "docs" / "datos" / "sepi-geo01" / "exposure_by_sector.csv"
        with csv_path.open(encoding="utf-8", newline="") as f:
            fila = next(r for r in csv.DictReader(f) if r["punto"] == "les_angles" and r["variante"] == "V3"
                        and r["sector_procedencia"] == "225.0")
        self.assertEqual(oro.load()["puntos"]["les_angles"]["abrigo_grados"][10], round(float(fila["angulo_abrigo_grados"]), 1))

    def test_tablas_cargan_dentro_de_un_zipapp(self):
        import subprocess
        import tempfile
        import zipfile
        src = Path(__file__).resolve().parents[1] / "src"
        with tempfile.TemporaryDirectory() as td:
            pyz = Path(td) / "t.pyz"
            with zipfile.ZipFile(pyz, "w") as z:
                for n in ("pirineo_orografia.py", "pirineo_orografia.json"):
                    z.write(src / n, n)
                z.writestr("__main__.py", "import pirineo_orografia as o\nd = o.load()\nprint(d['puntos']['das']['cpi'] if d else 'NONE')\n")
            out = subprocess.run([sys.executable, "-I", str(pyz)], capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotEqual(out.stdout.strip(), "NONE")
            if sys.platform != "win32":
                # macOS temp directories can be reached through /var -> /private/var.
                alias = Path(td) / "alias"
                alias.symlink_to(Path(td).resolve(), target_is_directory=True)
                via_alias = subprocess.run([sys.executable, "-I", str(alias / pyz.name)],
                                           capture_output=True, text=True, timeout=60)
                self.assertEqual(via_alias.returncode, 0, via_alias.stderr)
                self.assertEqual(via_alias.stdout.strip(), out.stdout.strip())

    def test_tablas_reales_das_es_cubeta_y_masella_menos(self):
        real = oro.load()
        self.assertIsNotNone(real)
        self.assertGreater(real["puntos"]["das"]["cpi"], 2 * real["puntos"]["masella"]["cpi"])
        self.assertEqual(len(real["carreteras"]), 14)


class Carreteras(unittest.TestCase):
    def test_fallo_de_red_es_unknown_no_via_libre(self):
        def boom(url):
            raise TimeoutError
        st = roads.estado_oficial(boom)
        for k in ("sct", "bison_fute"):
            self.assertEqual(st["fuentes"][k]["estado"], "UNKNOWN")
            self.assertIsNone(st["fuentes"][k]["incidencias"])

    def test_xml_corrupto_es_unknown(self):
        st = roads.estado_oficial(lambda url: b"<no-cierra")
        self.assertEqual(st["fuentes"]["sct"]["estado"], "UNKNOWN")
        self.assertEqual(st["fuentes"]["bison_fute"]["estado"], "UNKNOWN")

    def test_xml_valido_sin_registros_es_unknown(self):
        st = roads.estado_oficial(lambda url: b"<root><nuevoFormato/></root>")
        self.assertEqual(st["fuentes"]["sct"]["estado"], "UNKNOWN")
        self.assertEqual(st["fuentes"]["bison_fute"]["estado"], "UNKNOWN")

    def test_registro_datex_ilegible_no_tumba_el_feed(self):
        dx = (b'<d><situationRecord><latitude>42,56</latitude><longitude>1.82</longitude></situationRecord>'
              b'<situationRecord><latitude>42.56</latitude><longitude>1.82</longitude><roadNumber>N20</roadNumber>'
              b'</situationRecord></d>')
        items, meta = roads.parse_datex(dx)
        self.assertEqual((len(items), meta["descartados_coordenadas"]), (1, 1))

    def test_palabras_completas(self):
        self.assertFalse(roads._is_meteo("Neutralisation de voie · service de police"))
        self.assertTrue(roads._is_meteo("Cadenes obligatòries per neu"))

    def test_fuera_de_la_zona_se_descarta(self):
        gml = (b'<r xmlns:gml="http://www.opengis.net/gml"><gml:featureMember><i><carretera>AP-7</carretera>'
               b'<gml:coordinates>2.9,41.5</gml:coordinates></i></gml:featureMember></r>')
        self.assertEqual(roads.parse_sct(gml)[0], [])

    def test_exposicion_cuenta_km_sobre_la_cota(self):
        d = doc_stub()
        e = roads.exposicion(d["carreteras"], {"das": {"lat": 42.38, "lon": 1.866, "cota": 1000}}, cpi_ref=3.0)
        self.assertEqual(e["carreteras"]["c16"]["km_sobre_cota"], 7.0)
        self.assertEqual(e["carreteras"]["c16"]["tramos_cubeta_km"], [[0.0, 7.0]])


if __name__ == "__main__":
    unittest.main()
