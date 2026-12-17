import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from alp_lifts import crosswalk, normalize


def way(oid, name, kind):
    return {"type": "way", "id": oid, "tags": {"name": name, "aerialway": kind},
            "nodes": [1, 2], "geometry": [{"lat": 42, "lon": 1},
                                         {"lat": 42.01, "lon": 1}]}


class TestAlpLifts(unittest.TestCase):
    def setUp(self):
        self.inventory = {"lifts": [
            {"id": "chair", "name": "Pista Llarga", "type": "TSC"},
            {"id": "carpet", "name": "Pista Llarga", "type": "CT"}]}

    def test_type_disambiguation(self):
        r = crosswalk(self.inventory, {"elements": [
            way(1, "TSC Pista Llarga", "chair_lift"),
            way(2, "Pista Llarga", "magic_carpet")]})
        self.assertEqual([x["candidate_ids"] for x in r["results"]], [["way/1"], ["way/2"]])
        self.assertFalse(r["operational_graph_ready"])
        self.assertIsNone(r["results"][0]["operational_state"])

    def test_multiple_candidates(self):
        r = crosswalk(self.inventory, {"elements": [
            way(1, "Pista Llarga", "chair_lift"), way(2, "Pista Llarga", "chair_lift")]})
        self.assertEqual([x["status"] for x in r["results"]], ["ambiguous", "unmatched"])

    def test_accent(self):
        self.assertEqual(normalize("TSD Cadí-Moixeró"), "cadi moixero")

    def test_alias_and_type(self):
        inv={"lifts":[{"id":"masella:tgv","name":"TGV","type":"TSD"}]}
        r=crosswalk(inv,{"elements":[way(1,"TSD TGV Masella","chair_lift"),
                                      way(2,"TGV Masella","magic_carpet")]})
        self.assertEqual(r["results"][0]["candidate_ids"],["way/1"])
        self.assertFalse(r["results"][0]["reviewed"])

    def test_gondola_sections_not_unique(self):
        inv={"lifts":[{"id":"la-molina:cadi","name":"Telecabina Cadí-Moixeró","type":"TCB"}]}
        r=crosswalk(inv,{"elements":[way(1,"TCB Cadí-Moixeró","gondola"),
                                      way(2,"Telecabina Cadí-Moixeró","gondola")]})
        self.assertEqual(r["results"][0]["status"],"ambiguous")

    def test_partial_response(self):
        with self.assertRaises(ValueError):
            crosswalk(self.inventory, {"elements": [], "remark": "timeout"})

    def test_official_inventory(self):
        inv = json.loads((ROOT / "docs/datos/alp/lifts-20261217.json").read_text())
        self.assertEqual(len(inv["lifts"]), 33)
        self.assertEqual(len({x["id"] for x in inv["lifts"]}), 33)
        self.assertEqual(sum(x["domain"] == "masella" for x in inv["lifts"]), 17)
        self.assertEqual(sum(x["domain"] == "la-molina" for x in inv["lifts"]), 16)
        self.assertTrue(all(x["source"].startswith("https://") for x in inv["lifts"]))


if __name__ == "__main__":
    unittest.main()
