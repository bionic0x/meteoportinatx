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


if __name__ == "__main__":
    unittest.main()
