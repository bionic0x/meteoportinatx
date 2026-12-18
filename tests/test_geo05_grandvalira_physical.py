"""Integration of existing AX kernels without fabricating DEM measurements."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from geo05_grandvalira_physical import replay  # noqa: E402


def features():
    return [{"properties": {"capa": "pista", "osm_id": "way/1"},
             "geometry": {"type": "LineString",
                          "coordinates": [[1.0, 42.0], [1.01, 42.0], [1.02, 42.0]]}}]


class PhysicalReplayTests(unittest.TestCase):
    def test_descending_profile(self):
        z = {(1.0, 42.0): 2300, (1.01, 42.0): 2200, (1.02, 42.0): 2100}
        graph, result = replay(features(), z.get)
        self.assertEqual(graph["summary"]["dem_valid_vertices"], 3)
        self.assertEqual(result["profiles"]["way/1"]["endpoint_drop_m"], 200)
        self.assertEqual(result["strict_descent_sensitivity"][0]["max_strict_descent_m"], 200)
        self.assertIsNone(result["summary"]["operational_skiable_vertical_m"])

    def test_missing_dem_not_interpolated(self):
        graph, result = replay(features(), lambda p: 2300 if p[0] == 1.0 else None)
        self.assertEqual(graph["summary"]["dem_valid_vertices"], 1)
        self.assertFalse(result["profiles"]["way/1"]["complete"])
        self.assertIsNone(result["profiles"]["way/1"]["endpoint_drop_m"])
