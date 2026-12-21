import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_das_coldpool_proxy import contrast,sign_state

class Contract(unittest.TestCase):
    def test_reference(self):
        self.assertAlmostEqual(contrast(0,-6.5,1000,2000),0)
        self.assertAlmostEqual(contrast(-2,-6.5,1000,2000),-2)
        self.assertIsNone(contrast(0,0,1000,900))
    def test_support(self):
        self.assertEqual(sign_state([-1,-2]),"NEGATIVE_BOTH")
        self.assertEqual(sign_state([-1,1]),"MIXED")
        self.assertEqual(sign_state([0,2]),"NONNEGATIVE_BOTH")
        self.assertEqual(sign_state([None,-1]),"UNKNOWN")
