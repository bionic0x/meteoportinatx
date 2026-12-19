import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_preserve import ARTIFACTS


class DurableRadiationReplayTests(unittest.TestCase):
    def test_decoded_original_pin(self):
        self.assertEqual(ARTIFACTS[17308880737], (50484955862, 1771,
            "eba806a7f606f0c48ca82ffd9128b223d573acffab6e62bc3fd646b280039175"))

    def test_all_six_inputs_registered(self):
        self.assertTrue({17302904226,17238009090,17304133904,17306023376,
                         17307520137,17308880737}.issubset(ARTIFACTS))
        workflow=(Path(__file__).resolve().parents[1]/".github/workflows/geo05-grandvalira-radiative-interval.yml").read_text()
        self.assertNotIn("actions/artifacts/",workflow)
        self.assertIn("github.event_name == 'workflow_dispatch'",workflow)
        self.assertIn("refs/heads/main",workflow)
        for aid in (17302904226,17238009090,17304133904,17306023376,17307520137,17308880737):
            self.assertIn(f"--restore {aid}",workflow)
