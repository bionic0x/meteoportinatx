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
        self.assertEqual(set(pi.CNP_STATIONS), {"envalira", "bordesdenvalira", "tarter", "incleslovellanegra"})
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
             mock.patch.object(pi.pd, "http_get", side_effect=OSError("offline")) as http:
            pi.src_cnp()
        urls = [c.args[0] for c in http.call_args_list]
        self.assertEqual(len(urls), 4)
        self.assertFalse(any("baqueira" in u or "cerler" in u for u in urls))


if __name__ == "__main__":
    unittest.main()
