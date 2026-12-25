import unittest

from scripts.alice_ideib import screen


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
