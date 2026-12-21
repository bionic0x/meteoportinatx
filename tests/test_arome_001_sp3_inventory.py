import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_001_sp3_inventory import KEYS, URL

class Contract(unittest.TestCase):
    def test_inventory(self):
        self.assertIn("edition",KEYS)
        self.assertIn("indicatorOfParameter",KEYS)
        self.assertIn("/001/SP3/",URL)
