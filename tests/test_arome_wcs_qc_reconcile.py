import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_wcs_qc_reconcile import qc,coverage_url

class Contract(unittest.TestCase):
    def test_numeric_qc(self):
        r=qc(270,269,100.004032,.000244,.000244,.015625)
        self.assertEqual(r["state"],"VALID")
        self.assertEqual(r["rh_qc"],100)
        self.assertEqual(qc(270,270.00058,100,.000244,.000244,.015625)["state"],"SUSPECT")
        self.assertEqual(qc(270,269,101,.000244,.000244,.015625)["state"],"UNKNOWN")
    def test_subset(self):
        p=parse_qs(urlsplit(coverage_url("0025","tw2",375,6)).query)
        self.assertEqual(p["subset"],["time(21600)","height(375)","lat(42.25,42.50)","long(1.65,1.95)"])
        with self.assertRaises(ValueError):coverage_url("001","tw2",375)
        with self.assertRaises(ValueError):coverage_url("0025","terrain",2)
