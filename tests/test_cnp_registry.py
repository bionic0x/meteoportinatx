"""OBS-NET: registro de estaciones de Clima y Nieve Pirineos (solo las activas con coordenadas se consultan)."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo as pi  # noqa: E402


class Registry(unittest.TestCase):
    def test_only_active_with_coordinates_are_queried(self):
        andorra = {"envalira", "bordesdenvalira", "tarter", "incleslovellanegra"}
        central = {"baqueira", "salardu", "llanos", "cerler", "benasque", "anciles", "castejon", "sos", "villanova", "sesue", "laspaules"}       # 17/12/2026: coordenadas del operador
        self.assertEqual(set(pi.CNP_STATIONS), andorra | central)
        prepared = {k for k, r in pi.CNP_REGISTRY.items() if not r["activa"]}
        self.assertTrue(prepared)
        self.assertFalse(prepared & set(pi.CNP_STATIONS))
        self.assertTrue(all(pi.CNP_REGISTRY[k]["lat"] is None for k in prepared))   # sin coordenadas inventadas

    def test_registry_fields_and_priorities(self):
        for sid, r in pi.CNP_REGISTRY.items():
            self.assertEqual(set(r), {"nombre", "lat", "lon", "zona", "prioridad", "activa"}, sid)
            self.assertIn(r["prioridad"], ("P0", "P1", "P2"))
            self.assertTrue(r["nombre"].endswith("(CNP)"))

    def test_adapter_requests_only_active_stations(self):
        with mock.patch.dict(os.environ, {pi.CNP_PERMISSION_ENV: "1", "METEO_PUBLIC_BUILD": "0"}), \
             mock.patch.object(pi.pd, "http_get", return_value=b"") as http:      # responde, sin datos
            self.assertEqual(pi.src_cnp(), [])
        urls = [c.args[0] for c in http.call_args_list]
        self.assertEqual(len(urls), len(pi.CNP_STATIONS))
        self.assertFalse(any("pladeberet" in u or "portalet" in u for u in urls))         # pendientes: ninguna petición
        self.assertIn("https://www.climaynievepirineos.com/estaciones/llanosdelhospital/tabla_llanos.htm", urls)
        self.assertIn("https://www.climaynievepirineos.com/estaciones/cerler/tabla_cerler.htm", urls)

    def test_central_stations_inside_box_and_in_their_domain(self):
        import pirineo_dominios as dm
        a = dm.assign_stations(pi.CNP_REGISTRY)
        for sid in {"baqueira", "salardu", "llanos", "cerler", "benasque", "anciles", "castejon", "sos", "villanova", "sesue", "laspaules"}:
            with self.subTest(estacion=sid):
                r = pi.CNP_REGISTRY[sid]
                self.assertTrue(pi.BOX["lat_s"] <= r["lat"] <= pi.BOX["lat_n"] and pi.BOX["lon_w"] <= r["lon"] <= pi.BOX["lon_e"])
                self.assertEqual(a[sid]["estado"], "ACTIVA")
                self.assertIn(a[sid]["dominio"], ("aran", "benasque"))
                self.assertLess(r["lon"], pi.INVERSION_LON_MIN)

    def test_inversion_is_eastern_only(self):
        east = [{"alt": 1000 + 300 * i, "T": 5.0 - 2.0 * i, "edad_min": 10, "lon": 1.6} for i in range(4)]
        west = [{"alt": 900 + 300 * i, "T": -4.0 + 4.0 * i, "edad_min": 10, "lon": 0.5} for i in range(4)]
        self.assertEqual(pi.obs_inversion(east + west), pi.obs_inversion(east))
        self.assertIsNone(pi.obs_inversion(west))                    # solo el oeste: sin diagnóstico oriental


if __name__ == "__main__":
    unittest.main()
