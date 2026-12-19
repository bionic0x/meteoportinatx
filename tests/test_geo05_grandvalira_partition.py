import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_partition import classify, summarize, FIELDS, TIMES


class PartitionTests(unittest.TestCase):
    def row(self):
        return {"latitude":42.56,"longitude":1.64,"elevation":2100,"utc_offset_seconds":0,
                "hourly":{"time":[TIMES[0].isoformat()],**{k:[v] for k,v in zip(FIELDS,(100,60,40,150))}},
                "hourly_units":{k:"W/m²" for k in FIELDS}}

    def test_closure(self):
        self.assertEqual(classify(100,60,40,150),"PASS")
        self.assertEqual(classify(100,60,30,150),"CLOSURE_FAIL")
        self.assertEqual(classify(100,60,40,50),"DIRECT_EXCEEDS_DNI")
        self.assertEqual(classify(0,0,0,0),"PASS")
        self.assertEqual(classify(0,0,0,1),"NONZERO_COMPONENT_AT_ZERO_GHI")
        self.assertEqual(classify(100,None,40,150),"MISSING_OR_INVALID_FIELD")

    def test_matching_archive(self):
        r=self.row()
        v=summarize(r,"icon_eu",42.56,1.64,r)
        self.assertEqual(v["counts"]["MATCHED_POSITIVE_PARTITION"],1)
        self.assertEqual(v["counts"]["MISSING_HOUR"],71)
        old=self.row()
        old["hourly"][FIELDS[0]]=[110]
        self.assertEqual(summarize(r,"icon_eu",42.56,1.64,old)["counts"]["GHI_MISMATCH"],1)
        old["latitude"]=42.55
        self.assertFalse(summarize(r,"icon_eu",42.56,1.64,old)["same_grid_as_previous"])

    def test_units_and_axis(self):
        r=self.row()
        r["hourly_units"][FIELDS[1]]="J/m²"
        self.assertEqual(summarize(r,"icon_eu",42.56,1.64)["counts"]["MISSING_OR_INVALID_FIELD"],1)
        r["hourly"]["time"]=["2026-12-18T17:00:00+01:00"]
        with self.assertRaises(ValueError):
            summarize(r,"icon_eu",42.56,1.64)
