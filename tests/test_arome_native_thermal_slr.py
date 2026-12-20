import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_native_thermal_slr as p


class ThermalSLR(unittest.TestCase):
    def test_below_ground_not_used(self):
        levels={q:{"t":263.16,"z":(1000-q)*100} for q in p.LEVELS}
        levels[850]["t"]=320
        result=p.slr_profile(83000,263.16,levels)
        self.assertEqual(result["state"],"EXPERIMENTAL")
        self.assertEqual(result["slr"],20)
        self.assertNotIn(850,result["levels_hpa"])

    def test_missing_and_inversion(self):
        levels={q:{"t":270,"z":(1000-q)*100} for q in p.LEVELS}
        del levels[700]
        self.assertEqual(p.slr_profile(83000,270,levels)["reason"],"MISSING_ABOVE_GROUND_LEVEL")
        levels[700]={"t":270,"z":1}
        self.assertEqual(p.slr_profile(83000,270,levels)["reason"],"NONMONOTONIC_HEIGHT")
        self.assertEqual(p.slr_profile(None,270,levels)["state"],"UNKNOWN")
