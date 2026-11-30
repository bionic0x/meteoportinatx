"""GEO-07: plan de peticiones al CDS (sin red ni credenciales)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import geo07_cds as g  # noqa: E402


class FakeClient:
    def __init__(self):
        self.calls = []

    def retrieve(self, dataset, request, target):
        self.calls.append((dataset, request["year"][0], request["month"][0]))
        Path(target).write_bytes(b"nc")


class Plan(unittest.TestCase):
    def test_monthly_chunks_and_area(self):
        doc = g.plan(2015, 2025, ["era5-pl", "era5-sl", "cerra-pl"])
        self.assertEqual(len(doc["peticiones"]), 3 * 11 * 12)
        feb = next(r for r in doc["peticiones"] if r["id"] == "era5-pl-2016-02")
        self.assertEqual(len(feb["request"]["day"]), 29)                   # bisiesto
        self.assertEqual(feb["request"]["area"], g.AREA)
        self.assertEqual(feb["request"]["pressure_level"], g.LEVELS)
        cerra = next(r for r in doc["peticiones"] if r["dataset"] == "reanalysis-cerra-pressure-levels")
        self.assertNotIn("area", cerra["request"])
        self.assertEqual(len(cerra["request"]["time"]), 8)
        self.assertTrue(all(len(r["id"]) < 30 for r in doc["peticiones"]))

    def test_run_refuses_repo_destination_and_resumes(self):
        doc = g.plan(2021, 2021, ["era5-sl"])
        with self.assertRaises(SystemExit):
            g.run(doc, ROOT / "datos-cds", client=FakeClient())
        with tempfile.TemporaryDirectory() as t:
            c = FakeClient()
            first = g.run(doc, t, max_n=2, client=c)
            self.assertEqual(first["descargadas"], ["era5-sl-2021-01", "era5-sl-2021-02"])
            second = g.run(doc, t, max_n=1, client=c)
            self.assertEqual(second["ya_existian"], ["era5-sl-2021-01", "era5-sl-2021-02"])
            self.assertEqual(second["descargadas"], ["era5-sl-2021-03"])
            self.assertFalse(any(Path(t).rglob("*.part")))

    def test_cli_plan_downloads_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "plan.json"
            self.assertEqual(g.main(["plan", "--out", str(out), "--desde", "2024", "--hasta", "2024",
                                     "--datasets", "era5-pl"]), 0)
            self.assertIn("reanalysis-era5-pressure-levels", out.read_text())


if __name__ == "__main__":
    unittest.main()
