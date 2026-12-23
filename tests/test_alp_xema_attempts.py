import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_xema


class Attempts(unittest.TestCase):
    def test_isolated_failed_attempts(self):
        with patch("alp_xema.urllib.request.urlopen",side_effect=TimeoutError):
            with alp_xema.observe_attempts() as stats:
                for _ in range(2):
                    with self.assertRaises(TimeoutError):
                        alp_xema.fetch("dataset",{"filter":"private"})
            with alp_xema.observe_attempts() as fresh:
                self.assertEqual(fresh["hours_utc"],{})
        self.assertEqual(sum(stats["hours_utc"].values()),2)
        self.assertFalse(stats["global_budget_verified"])
        self.assertNotIn("private",json.dumps(stats))
