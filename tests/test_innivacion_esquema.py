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


if __name__ == "__main__":
    unittest.main()
