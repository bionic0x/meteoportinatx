"""Static contract for conservative separation of publication and CI."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PagesTriggerContract(unittest.TestCase):
    def test_publication_paths(self):
        text = (ROOT / ".github/workflows/deploy.yml").read_text()
        trigger = text.split("\npermissions:", 1)[0]
        self.assertIn("branches: [main]", trigger)
        self.assertIn("'src/**'", trigger)
        self.assertIn("'scripts/**'", trigger)
        self.assertLess(trigger.index("'scripts/**'"), trigger.index("'!scripts/alp_pressure_reference_probe.py'"))
        self.assertNotIn("'tests/**'", trigger)
        self.assertIn("'docs/ZONAS-MODULARES.md'", trigger)
        self.assertIn("'docs/FORECAST-LEDGER-P0.md'", trigger)
        self.assertIn("workflow_dispatch:", trigger)
        self.assertIn("cron: '23 */6 * * *'", trigger)

    def test_regression_still_runs_on_all_main_pushes(self):
        trigger = (ROOT / ".github/workflows/ci.yml").read_text().split("\npermissions:", 1)[0]
        self.assertIn("branches: [main, release/0.8.0-dev]", trigger)
        self.assertIn("pull_request:", trigger)
        self.assertIn("workflow_dispatch:", trigger)
        self.assertNotIn("paths:", trigger)
        self.assertNotIn("paths-ignore:", trigger)


if __name__ == "__main__":
    unittest.main()
