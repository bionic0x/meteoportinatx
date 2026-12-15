"""Regresiones de la depuración al consolidar #153 (relieve F3) y #154 (temporadas de nieve) en main.

Cada prueba fija un fallo encontrado en la revisión: ausente ≠ 0, sin mirar al futuro, comparaciones sobre las mismas
muestras y la clave de AEMET solo hacia su propio servidor.
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(f"dep_{nombre}", ROOT / "scripts" / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ver = cargar("f3_verificar")
f3 = cargar("f3_prevision10d")
cc = cargar("contraste_cubeta_capcir")
tn = cargar("temporadas_nieve")
fc = cargar("f3_carreteras")


class SumaCuantiles(unittest.TestCase):
    diario = {"2026-12-15": {"p": [1, 2, 3]}, "2026-12-16": {"p": [1, 2, 3]}}

    def test_periodo_mas_largo_que_la_emision_es_unknown(self):
        self.assertIsNone(ver.suma_cuantiles(self.diario, "2026-12-15", "2026-12-30", "p"))

    def test_dia_intermedio_ausente_es_unknown(self):
        d = {"2026-12-15": {"p": [1, 2, 3]}, "2026-12-17": {"p": [1, 2, 3]}}
        self.assertIsNone(ver.suma_cuantiles(d, "2026-12-15", "2026-12-17", "p"))

    def test_periodo_completo_suma(self):
        self.assertEqual(ver.suma_cuantiles(self.diario, "2026-12-15", "2026-12-16", "p"), [2, 4, 6])

    def test_total_por_miembro_solo_si_el_periodo_coincide(self):
        k = ver.VARIANTES["bruto"]
        cota = {"diario": {"2026-12-15": {k: [1, 2, 3]}, "2026-12-16": {k: [1, 2, 3]}},
                ver.TOTALES["bruto"]: [1.5, 4, 7]}
        self.assertEqual(ver.cuantiles_periodo(cota, "2026-12-15", "2026-12-16", "bruto"),
                         ([1.5, 4, 7], "total_por_miembro"))
        q, _ = ver.cuantiles_periodo(cota, "2026-12-15", "2026-12-30", "bruto")  # más largo que la emisión
        self.assertIsNone(q)

    def test_variantes_sobre_las_mismas_filas(self):
        dia = {ver.VARIANTES["bruto"]: [1, 2, 3], ver.VARIANTES["A"]: [1, 2, 3], ver.VARIANTES["B"]: None}
        diario = {"2026-12-15": dia, "2026-12-16": dia}  # periodo de un día dentro de dos: suma diaria
        prev = {"estaciones": {"x": {"cotas": {"1800": {"diario": diario}}}}}
        obs = [{"estacion": "x", "cota_m": "1800", "desde": "2026-12-15", "hasta": "2026-12-15",
                "nieve_nueva_cm": "2"}]
        res = ver.verificar(prev, obs)
        self.assertEqual({v: res["metricas"][v]["n"] for v in ver.VARIANTES}, {v: 0 for v in ver.VARIANTES})

    def test_variante_no_publicada_no_descarta_la_fila(self):
        # emisión anterior a la variante C: bruto, A y B se puntúan; C queda sin dato y fuera del veredicto
        dia = {ver.VARIANTES[v]: [1, 2, 3] for v in ("bruto", "A", "B")}
        prev = {"estaciones": {"x": {"cotas": {"1800": {"diario": {"2026-12-15": dia, "2026-12-16": dia}}}}}}
        obs = [{"estacion": "x", "cota_m": "1800", "desde": "2026-12-15", "hasta": "2026-12-15",
                "nieve_nueva_cm": "2"}] * 5
        res = ver.verificar(prev, obs)
        self.assertEqual({v: res["metricas"][v]["n"] for v in ver.VARIANTES}, {"bruto": 5, "A": 5, "B": 5, "C": 0})
        self.assertEqual(res["veredicto"]["estado"], "OK")
        self.assertNotEqual(res["veredicto"]["mejor_crps"], "C")


class ContrasteArome(unittest.TestCase):
    """PR #157: un resumen de variante en UNKNOWN (texto) no debe abortar la emisión F3."""

    def dt(self, mm):
        return {"hourly": {"time": [f"2026-12-15T{h:02d}:00" for h in range(24)], "precipitation": [mm] * 24}}

    def test_variante_unknown_no_rompe_y_queda_unknown(self):
        cotas = {"2400": {"diario": {"2026-12-15": {"nieve_cm_p10_p50_p90": [1, 4, 8],
                                                    "nieve_cm_relieve_A_p10_p50_p90": [1, 6, 9],
                                                    "nieve_cm_relieve_B_p10_p50_p90": "UNKNOWN",
                                                    "nieve_cm_relieve_C_p10_p50_p90": "UNKNOWN"}}}}
        r = f3.contraste_arome(self.dt(0.2), self.dt(0.1), cotas, {"techo": 2400})["2026-12-15"]
        self.assertEqual(r["factor_A"], 1.5)
        self.assertEqual((r["factor_B"], r["factor_C"]), ("UNKNOWN", "UNKNOWN"))

    def test_base_unknown_no_rompe(self):
        cotas = {"2400": {"diario": {"2026-12-15": {"nieve_cm_p10_p50_p90": "UNKNOWN",
                                                    "nieve_cm_relieve_A_p10_p50_p90": [1, 6, 9]}}}}
        r = f3.contraste_arome(self.dt(0.2), self.dt(0.1), cotas, {"techo": 2400})["2026-12-15"]
        self.assertEqual(r["factor_A"], "UNKNOWN")

    def test_variante_recomendada_solo_si_se_publica(self):
        c_unknown = {"2400": {"diario": {"d": {"nieve_cm_relieve_C_p10_p50_p90": "UNKNOWN",
                                               "nieve_cm_relieve_B_p10_p50_p90": [1, 2, 3]}}}}
        self.assertEqual(f3.recomendada(c_unknown, True), "B")
        c_ok = {"2400": {"diario": {"d": {"nieve_cm_relieve_C_p10_p50_p90": [1, 2, 3]}}}}
        self.assertEqual(f3.recomendada(c_ok, True), "C")
        self.assertEqual(f3.recomendada(c_ok, False), "UNKNOWN")


class ContrasteCubeta(unittest.TestCase):
    def test_emision_posterior_al_inicio_de_la_noche_no_se_usa(self):
        cub = {"cubeta_base": {"2026-12-15": {"tmin_modelo_p50": -5.0, "tmin_cubeta_p50_p10": [-12.0, -14.0]}}}
        obs = [{"noche": "2026-12-15", "estacion": "x", "tmin_obs_c": "-11"}]
        tarde = [{"emitido_utc": "2026-12-15T22:00+00:00", "estaciones": {"x": cub}}]
        self.assertEqual(cc.contrastar(obs, tarde)["estaciones"], {})
        temprana = [{"emitido_utc": "2026-12-15T06:00+00:00", "estaciones": {"x": cub}}]
        self.assertEqual(cc.contrastar(obs, temprana)["estaciones"]["x"]["n"], 1)


class Temporadas(unittest.TestCase):
    def test_correlacion_sin_definir_es_unknown(self):
        self.assertIsNone(tn.redondear(tn.pearson([1, 1, 1], [2, 3, 4])))  # null en el JSON, no rompe ni es 0
        self.assertEqual(tn.redondear(0.123), 0.12)

    def test_redireccion_a_otro_servidor_pierde_la_clave(self):
        import io
        import urllib.request
        req = urllib.request.Request("https://opendata.aemet.es/x", headers={"api_key": "SECRETO-DE-PRUEBA"})
        h = tn._SinClaveFuera()
        fuera = h.redirect_request(req, io.BytesIO(), 302, "Found", {}, "https://otro.example/y")
        self.assertNotIn("api_key", {k.lower() for k in fuera.headers})
        dentro = h.redirect_request(req, io.BytesIO(), 302, "Found", {}, "https://opendata.aemet.es/z")
        self.assertIn("api_key", {k.lower() for k in dentro.headers})

    def test_clave_aemet_no_viaja_a_otro_servidor(self):
        llamadas = []

        def falso_get(url, timeout=600, headers=None):
            llamadas.append((url, dict(headers or {})))
            if "opendata/api" in url:
                return json.dumps({"estado": 200, "datos": "https://otro.example/datos.json"}).encode()
            return b"[]"

        orig = tn.get
        tn.get = falso_get
        try:
            tn.aemet("/api/x", "SECRETO-DE-PRUEBA")
        finally:
            tn.get = orig
        self.assertIn("api_key", llamadas[0][1])
        self.assertNotIn("api_key", llamadas[1][1])


class RellenoDeterminista(unittest.TestCase):
    """R6: HR = 0 no deja calcular Tw; antes rompía con TypeError en min(None, None)."""

    def test_humedad_cero_es_unknown_y_no_rompe(self):
        r = fc.rel.relleno_determinista({"time": ["2026-12-23T10:00", "2026-12-23T11:00"],
                                         "temperature_2m": [-3.0, -3.0], "relative_humidity_2m": [0, 0],
                                         "precipitation": [1.0, 1.0]}, 1900, 1900)
        d = r["dias"]["2026-12-23"]
        self.assertEqual((d["nieve_cm"], d["tw_min"], d["horas_sin_tw"]), ("UNKNOWN", "UNKNOWN", 2))

    def test_una_hora_sin_tw_no_suma_cero(self):
        r = fc.rel.relleno_determinista({"time": ["2026-12-23T10:00", "2026-12-23T11:00"],
                                         "temperature_2m": [-3.0, -3.0], "relative_humidity_2m": [95, 0],
                                         "precipitation": [1.0, 1.0]}, 1900, 1900)
        d = r["dias"]["2026-12-23"]
        self.assertEqual((d["nieve_cm"], d["tw_min"]), ("UNKNOWN", "UNKNOWN"))     # mínimo de horas incompletas
        self.assertIsInstance(d["tw_min_parcial"], float)

    def test_hora_seca_sin_tw_no_vuelve_unknown_la_nieve(self):
        r = fc.rel.relleno_determinista({"time": ["2026-12-23T10:00", "2026-12-23T11:00"],
                                         "temperature_2m": [-3.0, -3.0], "relative_humidity_2m": [95, 0],
                                         "precipitation": [1.0, 0.0]}, 1900, 1900)
        d = r["dias"]["2026-12-23"]
        self.assertIsInstance(d["nieve_cm"], float)
        self.assertEqual((d["tw_min"], d["horas_sin_tw"]), ("UNKNOWN", 1))


class KmArome(unittest.TestCase):
    """R9: los km de AROME siguen el criterio de resumen_km y se publican por el túnel."""
    road = {"muestras": [{"km": 0.0}, {"km": 1.0}, {"km": 2.0}, {"km": 3.0}],
            "tuneles": [{"km_puerto_evitado": [1.0, 3.0]}]}
    seg = [1.0, 1.0, 1.0]

    def test_extremo_sin_dato_no_cuenta_como_cero(self):
        r = fc.km_arome(self.seg, {0: 0.0, 1: 2.0, 3: 5.0}, self.road)
        self.assertEqual((r["cota_inferior_km_nieve"], r["km_con_dato"]), (1.0, 1.0))  # solo el tramo 0–1 tiene dato
        self.assertEqual((r["km_nieve"], r["estado"]), ("UNKNOWN", "PARCIAL"))         # 2 de 3 km sin dato

    def test_umbral_exacto_cuenta_como_nieve(self):
        r = fc.km_arome(self.seg, {0: 0.0, 1: 0.5, 2: 0.0, 3: 0.0}, self.road)
        self.assertEqual(r["km_nieve"], 2.0)

    def test_un_extremo_con_nieve_marca_el_tramo_y_el_tunel_lo_evita(self):
        r = fc.km_arome(self.seg, {0: 0.0, 1: 0.0, 2: 1.0, 3: 0.0}, self.road)
        self.assertEqual((r["km_nieve"], r["km_con_dato"]), (2.0, 3.0))
        self.assertEqual((r["km_nieve_por_tunel"], r["km_con_dato_por_tunel"]), (0.0, 1.0))

    def test_sin_tunel_no_publica_campos_de_tunel(self):
        r = fc.km_arome(self.seg, {0: 1.0, 1: 0.0, 2: 0.0, 3: 0.0}, {"muestras": self.road["muestras"]})
        self.assertEqual(r, {"km_nieve": 1.0, "km_con_dato": 3.0})


if __name__ == "__main__":
    unittest.main()
