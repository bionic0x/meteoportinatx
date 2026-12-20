import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs72_frozen_recovery import combine, add_verified_fields

class Recovery(unittest.TestCase):
    def row(self, lead, value, field="strd"):
        return dict(metadata=dict(shortName=field,paramId=175 if field=="strd" else 169,
                    centre="ecmf",dataDate=20261218,dataTime=600,typeOfLevel="surface",
                    stepType="accum",stepUnits=1,startStep=0,endStep=lead,units="J m**-2"),
                    native_lat=42.5,native_lon=2.,value=value,sha256="test")
    def test_exact_overlap_recovers_pair(self):
        a={(9,"strd"):self.row(9,900000)}
        b={**a,(12,"strd"):self.row(12,1800000),(9,"ssrd"):self.row(9,900000,"ssrd"),
           (12,"ssrd"):self.row(12,1800000,"ssrd")}
        r=combine(a,b)
        self.assertEqual(r["supplemented_fields"],3)
        self.assertEqual(r["complete_intervals"],1)
        self.assertEqual(r["valid_field_intervals"],2)
    def test_mismatch(self):
        with self.assertRaises(ValueError):
            combine({(9,"strd"):self.row(9,1)},{(9,"strd"):self.row(9,2)})
    def test_no_overlap(self):
        with self.assertRaises(ValueError):
            combine({}, {(9,"strd"):self.row(9,1)})

    def test_selective_disjoint(self):
        a={(9,"strd"):self.row(9,1)}
        b={(12,"strd"):self.row(12,2)}
        self.assertEqual(len(add_verified_fields(a,b)),2)
        with self.assertRaises(ValueError):
            add_verified_fields(a,a)
