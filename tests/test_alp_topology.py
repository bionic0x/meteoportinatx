import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from alp_topology import candidates


def feature(oid, name, coords):
    return {"properties": {"capa": "pista", "osm_id": oid, "nombre": name},
            "geometry": {"type": "LineString", "coordinates": coords}}


class TestAlpTopology(unittest.TestCase):
    def test_exact_vertex_only(self):
        a = feature("way/1", "A", [[1, 42], [1.01, 42], [1.02, 42]])
        b = feature("way/2", "B", [[1.01, 42], [1.01, 42.01]])
        c = feature("way/3", "C", [[1.02001, 42], [1.03, 42]])
        r = candidates({"a": {"features": [a, c]}, "b": {"features": [b]}})
        self.assertEqual(r["shared_vertices"], 1)
        self.assertEqual(r["cross_domain_shared_vertices"], 1)
        self.assertEqual(r["junctions"][0]["members"][0]["roles"], ["interior"])
        self.assertIsNone(r["junctions"][0]["traversable"])
        self.assertFalse(r["operational_graph_ready"])

    def test_exclude_rings_and_unnamed(self):
        a = feature("way/1", "A", [[1, 42], [1.01, 42], [1, 42]])
        b = feature("way/2", "", [[1, 42], [1.02, 42]])
        r = candidates({"a": {"features": [a, b]}})
        self.assertEqual(r["unique_eligible_ways"], 0)
        self.assertEqual(r["stats"]["a"]["closed"], 1)
        self.assertEqual(r["stats"]["a"]["unnamed"], 1)

    def test_deduplicate_cross_domain_object(self):
        a = feature("way/1", "A", [[1, 42], [1.01, 42]])
        r = candidates({"a": {"features": [a]}, "b": {"features": [a]}})
        self.assertEqual(r["unique_eligible_ways"], 1)
        self.assertEqual(r["shared_vertices"], 0)
        self.assertEqual(r["ways"][0]["domains"], ["a", "b"])

    def test_invalid_coordinate(self):
        a = feature("way/1", "A", [[1, 42], [1, 91]])
        with self.assertRaises(ValueError):
            candidates({"a": {"features": [a]}})

    def test_archived_geo05(self):
        path = ROOT / "docs/datos/innivacion/osm"
        data = {d: json.loads((path / f"{d}.geojson").read_text(encoding="utf-8"))
                for d in ("masella", "la-molina")}
        r = candidates(data)
        self.assertEqual(r["stats"]["masella"]["total"], 105)
        self.assertEqual(r["stats"]["la-molina"]["total"], 65)
        self.assertEqual(r["unique_eligible_ways"], 155)
        self.assertEqual(r["shared_vertices"], 226)
        self.assertEqual(r["cross_domain_shared_vertices"], 0)


if __name__ == "__main__":
    unittest.main()
