import json
import unittest
from pathlib import Path

from scripts.alice_ideib import screen, screen_polygon


class TestIdeib(unittest.TestCase):
    def test_screen(self):
        def fetch(path, **params):
            if path.endswith("/query"):
                self.assertEqual(params["geometry"], "1,38,2,40")
                self.assertEqual(params["inSR"], 4326)
                return {"count": 0}
            return dict(id=int(path[1:]), geometryType="esriGeometryPolygon", name=path)

        report = screen([1, 38, 2, 40], fetch)
        self.assertEqual(report["coverage"], "unverified")
        self.assertEqual([row["status"] for row in report["layers"]],
                         ["approved", "approved", "pending", "pending", "potential"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            screen([2, 38, 1, 40])
        for response in ({}, {"count": False}, {"count": 1, "exceededTransferLimit": True}):
            def fetch(path, **params):
                if params:
                    return response
                return dict(id=1, geometryType="esriGeometryPolygon", name=path)

            with self.assertRaises(ValueError):
                screen([1, 38, 2, 40], fetch)

    def test_portinatx(self):
        path = Path(__file__).parent / "fixtures/alice/portinatx_83.geojson"
        data = json.loads(path.read_text(encoding="utf-8"))
        ring = data["features"][0]["geometry"]["coordinates"][0]
        self.assertEqual(len(ring), 37)

        def fetch(path, **params):
            if params:
                self.assertEqual(params["geometryType"], "esriGeometryPolygon")
                self.assertEqual(json.loads(params["geometry"])["rings"], [ring[::-1]])
                return {"count": 1}
            return dict(id=int(path[1:]), geometryType="esriGeometryPolygon", name=path)

        report = screen_polygon(data, fetch)
        self.assertEqual(report["input_feature_id"], 83)
        self.assertIsNone(report["input_layer"])
        self.assertEqual(len(report["layers"]), 5)
        ring.pop()
        with self.assertRaises(ValueError):
            screen_polygon(data, fetch)
