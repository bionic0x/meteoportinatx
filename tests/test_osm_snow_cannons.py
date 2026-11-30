"""GEO-05: capa OSM de cañones (sin red)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import osm_snow_cannons as osm  # noqa: E402


class Osm(unittest.TestCase):
    def test_geojson_class_c_odbl_and_counts(self):
        els = [{"type": "node", "id": 1, "lat": 42.5, "lon": 1.7, "tags": {"man_made": "snow_cannon", "snow_cannon": "fan"}},
               {"type": "way", "id": 2, "center": {"lat": 42.6, "lon": 1.8}, "tags": {"man_made": "snow_cannon"}},
               {"type": "node", "id": 3, "tags": {}}]                                  # sin coordenadas: fuera
        gj = osm.to_geojson(els)
        self.assertEqual(gj["metadata"]["recuento"], 2)
        self.assertEqual(gj["metadata"]["por_tipo"], {"fan": 1, "unknown": 1})
        self.assertEqual(gj["metadata"]["licencia"], "ODbL")
        self.assertTrue(all(f["properties"]["clase_evidencia"] == "C" and not f["properties"]["validado"] for f in gj["features"]))

    def test_queries(self):
        self.assertIn('area["ISO3166-1"="AD"]', osm.query(True, None))
        self.assertIn("(42.25,1.35,42.75,2.25)", osm.query(False, (42.25, 1.35, 42.75, 2.25)))


    def test_retries_on_502(self):
        import io
        import urllib.error
        calls = []

        def opener(req, timeout):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 502, "x", {}, io.BytesIO())
            return io.BytesIO(b'{"elements": []}')
        self.assertEqual(osm.fetch("q", opener=opener, sleep=lambda s: None), {"elements": []})
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
