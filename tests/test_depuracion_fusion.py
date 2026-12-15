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
        self.assertEqual(tn._r2(tn.pearson([1, 1, 1], [2, 3, 4])), "UNKNOWN")
        self.assertEqual(tn._r2(0.123), 0.12)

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
