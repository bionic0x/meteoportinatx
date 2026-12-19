import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs_radiation_72h import LEADS, native_interval

class NativeCoverage(unittest.TestCase):
    def row(self, lead, start, value, **kw):
        m = dict(shortName="strd",paramId=175,centre="ecmf",dataDate=20261218,dataTime=600,
                 typeOfLevel="surface",stepType="accum",stepUnits=1,startStep=start,endStep=lead,units="J m**-2")
        return dict(metadata=m,value=value,native_lat=42.5,native_lon=2.,sha256="test")|kw
    def test_denominator(self):
        self.assertEqual(len(LEADS),24)
        self.assertEqual(LEADS[-1],72)
    def test_native_interval(self):
        r=native_interval(None,self.row(3,0,2700000),3)
        self.assertEqual(r["mean_w_m2"],250)
        self.assertFalse(r["hourly_mean"])
    def test_nested_interval(self):
        r=native_interval(self.row(3,0,2700000),self.row(6,0,5400000),6)
        self.assertEqual(r["mean_w_m2"],250)
    def test_missing_adjacent(self):
        with self.assertRaises(ValueError):
            native_interval(self.row(3,0,2700000),self.row(9,0,8100000),9)
    def test_negative(self):
        with self.assertRaises(ValueError):
            native_interval(self.row(3,0,2700000),self.row(6,0,1),6)
