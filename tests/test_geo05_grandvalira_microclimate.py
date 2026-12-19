import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_microclimate import corrected, fixed_lapse, longest, summarize  # noqa: E402
from alp_microclimate import wet_bulb_psychro


class MicroclimateTests(unittest.TestCase):
    def setUp(self):
        self.v={"t_c":-3.,"td_c":-5.,"p_hpa":800.}
        self.base=wet_bulb_psychro(-3.,-5.,800.)

    def test_conditional_cooling(self):
        self.assertLess(corrected(self.v,-100,True,2,0), corrected(self.v,-100,True,1,0))
        self.assertAlmostEqual(corrected(self.v,-100,True,1,8),self.base)
        self.assertAlmostEqual(corrected(self.v,-100,False,2,0),self.base)
        self.assertAlmostEqual(corrected(self.v,100,True,2,0),self.base)
        self.assertIsNone(corrected(None,-100,True,2,0))

    def test_runs_and_unknown(self):
        self.assertEqual(longest([-5,-5,None,-5,-5,-5],-4),3)
        self.assertIsNone(summarize([[None]],[[None]]))
        with self.assertRaises(ValueError):
            summarize([[None]],[[-5]])

    def test_fixed_lapse_surface_identity(self):
        self.assertAlmostEqual(fixed_lapse(self.v,(2000,-3,-5,800,"surface"),2000),self.base)
        self.assertIsNone(fixed_lapse(None,None,2000))

    def test_threshold_accounting(self):
        s=summarize([[-3,-5,None]],[[-4,-5,None]])
        self.assertEqual(s["known"],2)
        self.assertEqual(s["thresholds"]["-4"]["new_cold_hours"],1)
        self.assertEqual(s["thresholds"]["-4"]["cannons_with_confirmed_run"]["4"],0)
