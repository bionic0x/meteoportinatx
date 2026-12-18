"""Coordinate-only topology tests: no skier routing inference."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from geo05_grandvalira_topology import audit, SOURCE  # noqa: E402


def feature(i, coords):
    return {"properties": {"capa": "pista", "osm_id": i},
            "geometry": {"type": "LineString", "coordinates": coords}}


class TopologyTests(unittest.TestCase):
    def test_pinned_snapshot(self):
        raw = SOURCE.read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),
                         "36b6df6bde2cdbf3bf6f1865224ef3622a4e7e62")
        result = audit(json.loads(raw))
        expected = {"features": 514, "vertices": 11120, "raw_edges": 12370,
                    "zero_segments": 0, "unique_edges": 11772, "repeated_edges": 597,
                    "redundant_occurrences": 598, "shared_vertices": 1270,
                    "components": 5, "component_sizes": [11112, 2, 2, 2, 2],
                    "raw_length_m": 449466, "unique_edge_length_m": 432693}
        for key, value in expected.items():
            self.assertEqual(result[key], value, key)
        self.assertFalse(result["operational_routing"])
        self.assertIsNone(result["direction"])

    def test_crossing_without_vertex_does_not_connect(self):
        result = audit({"features": [feature("a", [[0, 0], [1, 1]]),
                                     feature("b", [[0, 1], [1, 0]])]})
        self.assertEqual(result["components"], 2)

    def test_reversed_duplicate_edge(self):
        result = audit({"features": [feature("a", [[0, 0], [1, 1]]),
                                     feature("b", [[1, 1], [0, 0]])]})
        self.assertEqual(result["unique_edges"], 1)
        self.assertEqual(result["redundant_occurrences"], 1)
        self.assertEqual(result["components"], 1)

    def test_duplicate_id_rejected(self):
        f = feature("a", [[0, 0], [1, 1]])
        with self.assertRaises(ValueError):
            audit({"features": [f, f]})


if __name__ == "__main__":
    unittest.main()
