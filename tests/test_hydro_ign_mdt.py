import unittest
from pathlib import Path
import sys
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import hydro_ign_mdt as m

class TestMDT(unittest.TestCase):
    def test_scope(self):
        q=parse_qs(urlsplit(m.url("GetCoverage","image/tiff",("x","y"))).query)
        self.assertEqual(q["COVERAGEID"],[m.COVERAGE])
        self.assertEqual(q["SUBSET"],["x(370750,373500)","y(4327250,4330500)"])
    def test_format_fail_closed(self):
        with self.assertRaises(ValueError):m.url("GetCoverage","image/png",("x","y"))
    def test_missing_metadata(self):
        with self.assertRaises(ValueError):m.check_description(b"<CoverageDescriptions/>")
    def test_native_axes(self):
        raw=b'<CoverageDescriptions><CoverageId>Elevacion25831_5</CoverageId><Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/25831" axisLabels="x y"/><offsetVector>5 0</offsetVector><offsetVector>0 -5</offsetVector></CoverageDescriptions>'
        self.assertEqual(m.check_description(raw),("x","y"))
