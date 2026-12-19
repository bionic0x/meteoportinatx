"""Station acquisition concurrency must not be shared with PR contracts."""
from pathlib import Path
import unittest


class StationAcquisitionConcurrency(unittest.TestCase):
    def test_offline_runs_are_isolated_in_both_pilots(self):
        for name in ("alp-rc4-stations.yml", "alp-xema-station-profile.yml"):
            workflow = (Path(__file__).resolve().parents[1] / ".github/workflows" / name).read_text()
            with self.subTest(workflow=name):
                self.assertIn("github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && 'alp-xema-station-profile'", workflow)
                self.assertIn("format('alp-xema-station-contract-{0}', github.run_id)", workflow)
                self.assertIn("cancel-in-progress: false", workflow)
