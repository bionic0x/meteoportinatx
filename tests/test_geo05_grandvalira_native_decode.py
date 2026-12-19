import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_native_decode import interval_flux


class NativeDecodeTests(unittest.TestCase):
    def test_accumulation_interval(self):
        self.assertAlmostEqual(interval_flux(8881864,11727935,0,0,9,12),263.5250925925926)

    def test_reject_incompatible_intervals(self):
        for args in ((1,2,0,9,9,12),(2,1,0,0,9,12),(1,2,0,0,12,12),(float("nan"),2,0,0,9,12)):
            with self.assertRaises(ValueError):
                interval_flux(*args)
