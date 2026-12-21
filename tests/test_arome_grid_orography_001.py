import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_grid_orography_001 import URL, LIMIT, CYCLE

class Contract(unittest.TestCase):
    def test_fixed_source(self):
        self.assertIn("/"+CYCLE+"/arome/001/SP3/",URL)
        self.assertIn("__00H__",URL)
        self.assertEqual(LIMIT,180*1024**2)
