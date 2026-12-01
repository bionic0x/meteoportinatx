"""GEO-05: el esquema y los agregados de innivación son coherentes (sin dependencias)."""
import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Esquema(unittest.TestCase):
    def test_schema_has_three_tables_and_evidence_classes(self):
        s = json.loads((ROOT / "docs/datos/innivacion/esquema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(s["properties"]), {"snowmaking_assets", "snowmaking_hydraulics", "snowmaking_performance"})
        self.assertEqual(s["$defs"]["evidencia"]["enum"], ["A", "B", "C", "D"])
        self.assertIn("manufacturer_claim", s["$defs"]["fuente"]["properties"])

    def test_aggregates_unverified_rows_have_no_url_claimed_as_verified(self):
        rows = list(csv.DictReader((ROOT / "docs/datos/innivacion/agregados-20261130.csv").open(encoding="utf-8")))
        for r in rows:
            if r["verificado"] == "si":
                self.assertTrue(r["url"].startswith("https://"), r)
            if r["clase_evidencia"] == "PENDIENTE":
                self.assertEqual(r["verificado"], "no", r)
        simul = [r for r in rows if r["magnitud"] == "canones_simultaneos"]
        self.assertIn("NO total", simul[0]["nota"])


class FichasFabricantes(unittest.TestCase):
    def setUp(self):
        self.rows = list(csv.DictReader((ROOT / "docs/datos/innivacion/fichas-fabricantes.csv").open(encoding="utf-8")))

    def test_every_row_has_provenance_and_is_manufacturer_claim(self):
        self.assertGreater(len(self.rows), 0)
        for r in self.rows:
            self.assertTrue(r["url"].startswith("https://"), r)
            self.assertTrue(r["version_fecha"], r)
            self.assertEqual(r["manufacturer_claim"], "si", r)
            self.assertIn(r["clase_evidencia"], {"B", "PENDIENTE"}, r)
            self.assertIn(r["verificado"], {"si", "parcial", "no"}, r)

    def test_unpublished_flows_stay_unknown_not_zero(self):
        for r in self.rows:
            if r["magnitud"].startswith("caudal_agua"):
                self.assertNotIn(r["valor"].strip(), {"0", "0.0", ""}, r)
        tr10 = [r for r in self.rows if r["modelo"] == "TR10" and r["magnitud"] == "caudal_agua"]
        self.assertEqual(tr10[0]["valor"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
