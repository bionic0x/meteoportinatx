import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_gfs_native_radiation import validate, url

class NativeTests(unittest.TestCase):
    def meta(self, **kw):
        return dict(discipline=0,parameterCategory=5,parameterNumber=3,centre="kwbc",
                    typeOfLevel="surface",dataDate=20261218,dataTime=600,stepType="avg",
                    stepUnits=1,startStep=6,endStep=9,units="W m**-2")|kw
    def test_native_average(self):
        self.assertEqual(validate(self.meta(),9),("DLWRF",6))
    def test_wrong_cycle(self):
        with self.assertRaises(ValueError):
            validate(self.meta(dataTime=1200),9)
    def test_instant(self):
        with self.assertRaises(ValueError):
            validate(self.meta(stepType="instant"),9)
    def test_top(self):
        with self.assertRaises(ValueError):
            validate(self.meta(typeOfLevel="nominalTop"),9)
    def test_units(self):
        with self.assertRaises(ValueError):
            validate(self.meta(units="J m**-2"),9)
    def test_url(self):
        self.assertIn("var_DLWRF=on",url(9))
        with self.assertRaises(ValueError):
            url(240)
