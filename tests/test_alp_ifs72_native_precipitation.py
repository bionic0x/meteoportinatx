import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs72_native_precipitation import validate, verify_index, INDEXES, LEADS, PARAMS


class NativePrecipitation(unittest.TestCase):
    def meta(self, param="tp", lead=3):
        return dict(shortName=param,paramId=PARAMS[param],centre="ecmf",dataDate=20261218,
                    dataTime=600,typeOfLevel="surface",stepUnits=1,startStep=0,
                    endStep=lead,stepType="accum",units="m")
    def test_inventory(self):
        self.assertEqual(set(INDEXES),set(LEADS))
        self.assertEqual(len(INDEXES)*len(PARAMS),50)
    def test_metadata(self):
        for p in PARAMS:
            validate(self.meta(p),p,3)
            validate(self.meta(p,0),p,0)
    def test_wrong_statistic(self):
        with self.assertRaises(ValueError):
            validate(dict(self.meta(),stepType="instant"),"tp",3)
    def test_wrong_cycle(self):
        with self.assertRaises(ValueError):
            validate(dict(self.meta(),dataTime=1200),"tp",3)
    def test_zero_length_future(self):
        with self.assertRaises(ValueError):
            validate(dict(self.meta(),startStep=3),"tp",3)
    def test_index_changed(self):
        with self.assertRaises(ValueError):
            verify_index(b"wrong index",0)
